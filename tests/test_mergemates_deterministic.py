"""Stage 1's mate pairing: the same output on every run (#37), without holding the reads in memory (#323).

Why this exists
---------------
`src/scripts/assembly/utils/mergeQualFilteredMates.py` re-pairs the quality-filtered mates of
the two FASTQ files. It used to write them in Python `set` iteration order, which depends on
the per-process string-hash seed, so the read order changed on every run. The next step
(khmer `normalize-by-median.py`) depends on order, so different reads survived and the
assembled genome differed between runs of the same input (smoke runs: 235,645 vs 235,150 bp).

It also used to hold every read of both files, 8.9 GB for 1.4 million pairs of 300 bases, whatever memory
limit the user chose (#323). `SameOutputAsBefore`'s expected files are what that version wrote.

These tests run the real script as a subprocess under different `PYTHONHASHSEED` values, which
is how the pipeline itself runs it (a fresh interpreter per call).
"""

import os
import resource
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(REPO, "src", "scripts", "assembly", "utils", "mergeQualFilteredMates.py")

# Read ids as they appear after per-file quality filtering: most reads survive in both files,
# a few only in one (those are left out).
N_READS = 60
ONLY_IN_1 = {7, 23, 41}
ONLY_IN_2 = {12, 55}


def _fastq(ids, mate):
    out = []
    for i in ids:
        seq = "ACGT" * 10
        out.append("@read-%d/%d\n%s\n+\n%s\n" % (i, mate, seq, "I" * len(seq)))
    return "".join(out)


def _ids1():
    return [i for i in range(N_READS) if i not in ONLY_IN_2]


def _ids2():
    return [i for i in range(N_READS) if i not in ONLY_IN_1]


def run_merge(hash_seed=0, reads1=None, reads2=None, limit=None):
    """Run the script once on two files (by default the fixture); return {file name: text} of what it
    leaves. `limit` caps its memory, in bytes."""
    work = tempfile.mkdtemp(prefix="mergemates_")
    try:
        f1 = os.path.join(work, "s_hq_1.fastq")
        f2 = os.path.join(work, "s_hq_2.fastq")
        with open(f1, "w") as h:
            h.write(_fastq(_ids1(), 1) if reads1 is None else reads1)
        with open(f2, "w") as h:
            h.write(_fastq(_ids2(), 2) if reads2 is None else reads2)
        # one OpenBLAS thread: it reserves memory for each, which would count if the script imported numpy
        env = dict(os.environ, PYTHONHASHSEED=str(hash_seed), OPENBLAS_NUM_THREADS="1")
        cap = None if limit is None else (lambda: resource.setrlimit(resource.RLIMIT_DATA, (limit, limit)))
        result = subprocess.run([sys.executable, SCRIPT, f1, f2], cwd=work, env=env, preexec_fn=cap,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        if result.returncode:
            raise AssertionError("the script failed: " + result.stderr[-600:])
        outputs = {}
        for name in os.listdir(work):
            with open(os.path.join(work, name)) as h:
                outputs[name] = h.read()
        return outputs
    finally:
        shutil.rmtree(work)


class TestMergeMatesDeterministic(unittest.TestCase):

    def test_output_is_identical_across_hash_seeds(self):
        baseline = run_merge(hash_seed=0)
        for seed in (1, 2, 3, 4, 5):
            self.assertEqual(run_merge(hash_seed=seed), baseline,
                             "output changed with PYTHONHASHSEED=%d" % seed)

    def test_mates_stay_paired_in_input_order(self):
        out = run_merge(hash_seed=0)
        names1 = [l[1:].split("/")[0] for l in out["s_hq_1.fastq"].splitlines()[0::4]]
        names2 = [l[1:].split("/")[0] for l in out["s_hq_2.fastq"].splitlines()[0::4]]
        expected = ["read-%d" % i for i in _ids1() if i not in ONLY_IN_2 and i not in ONLY_IN_1]
        self.assertEqual(names1, expected, "paired reads not in file-1 input order")
        self.assertEqual(names2, names1, "record n of file 1 and file 2 are not mates")

    def test_only_the_two_paired_files_are_left(self):
        """Nothing read the file of unpaired reads, and stage 1 deleted it straight afterwards (#323)."""
        self.assertEqual(sorted(run_merge()), ["s_hq_1.fastq", "s_hq_2.fastq"])


def _record(header, seq, plus="+"):
    return "@%s\n%s\n%s\n%s\n" % (header, seq, plus, "I" * len(seq))


class SameOutputAsBefore(unittest.TestCase):
    """The order and the bytes of the pairs decide the genome, so they can't change (#323)."""

    def assert_merged(self, reads1, reads2, expected1, expected2):
        out = run_merge(reads1="".join(reads1), reads2="".join(reads2))
        self.assertEqual(out["s_hq_1.fastq"], "".join(expected1))
        self.assertEqual(out["s_hq_2.fastq"], "".join(expected2))

    def test_pairs_follow_file_1_whatever_the_order_of_file_2(self):
        a1, b1, c1, d1 = (_record(n + "/1", s) for n, s in zip("abcd", ("AC", "CCA", "GGTA", "TTACA")))
        a2, b2, c2, e2 = (_record(n + "/2", s) for n, s in zip("abce", ("GTTT", "GA", "CAT", "AAC")))
        self.assert_merged([a1, b1, c1, d1], [c2, e2, a2, b2], [a1, b1, c1], [a2, b2, c2])

    def test_casava_names_pair_and_keep_their_whole_header(self):
        a1, b1 = _record("M1:7:1 1:N:0:ACGT", "ACGT"), _record("M1:7:2 1:N:0:ACGT", "CCGT")
        a2, b2 = _record("M1:7:1 2:N:0:ACGT", "TTGT"), _record("M1:7:2 2:N:0:ACGT", "GGGT")
        self.assert_merged([a1, b1], [a2, b2], [a1, b1], [a2, b2])

    def test_prinseqs_plus_line_loses_its_name(self):
        self.assert_merged([_record("a 1:N:0", "ACGT", "+a 1:N:0")], [_record("a 2:N:0", "TTGT", "+a 2:N:0")],
                           [_record("a 1:N:0", "ACGT")], [_record("a 2:N:0", "TTGT")])

    def test_a_repeated_name_uses_its_first_record(self):
        a1, b1, a2, b2 = _record("a/1", "ACGT"), _record("b/1", "CC"), _record("a/2", "GTT"), _record("b/2", "TT")
        self.assert_merged([a1, _record("a/1", "AAAAA"), b1], [a2, b2, _record("a/2", "CCCCC")],
                           [a1, b1], [a2, b2])

    def test_lowercase_bases_and_quality_symbols_are_kept(self):
        a1, a2 = "@a/1\nacgN\n+\n@+!~\n", "@a/2\nNNgt\n+\n+@I#\n"
        self.assert_merged([a1], [a2], [a1], [a2])

    def test_no_pairs_leaves_two_empty_files(self):
        self.assert_merged([_record("a/1", "ACGT")], [_record("b/2", "ACGT")], [], [])

    def test_a_cut_off_record_stops_the_script(self):
        good, cut = _record("a/1", "ACGT"), "@a/2\nACGT\n+\nII\n"
        for reads1, reads2 in ((good, cut), (cut, good)):
            with self.subTest(reads1=reads1), self.assertRaisesRegex(AssertionError, "the script failed"):
                run_merge(reads1=reads1, reads2=reads2)


class ReadsAreNotHeldInMemory(unittest.TestCase):
    """#323. Holding these 60,000 pairs needs more than the limit; names and positions need about 10 MB."""

    LIMIT = 250 * 1024 * 1024

    def test_many_reads_fit_under_a_small_memory_limit(self):
        seq = "ACGTT" * 60
        reads1, reads2 = ("".join(_record("read-%d/%d" % (i, mate), seq) for i in range(60000)) for mate in (1, 2))
        out = run_merge(reads1=reads1, reads2=reads2, limit=self.LIMIT)
        self.assertTrue(out["s_hq_1.fastq"] == reads1 and out["s_hq_2.fastq"] == reads2)

    def test_the_limit_is_enough_for_a_few_reads(self):
        """So the test above is about the reads, not about starting Python."""
        self.assertIn("s_hq_1.fastq", run_merge(limit=self.LIMIT))


if __name__ == "__main__":
    unittest.main()
