"""Regression tests for #37: stage-1 mate pairing must give the same output on every run.

Why this exists
---------------
`src/scripts/assembly/utils/mergeQualFilteredMates.py` re-pairs the quality-filtered mates of
the two FASTQ files. It used to write them in Python `set` iteration order, which depends on
the per-process string-hash seed, so the read order changed on every run. The next step
(khmer `normalize-by-median.py`) depends on order, so different reads survived and the
assembled genome differed between runs of the same input (smoke runs: 235,645 vs 235,150 bp).

These tests run the real script as a subprocess under different `PYTHONHASHSEED` values, which
is how the pipeline itself runs it (a fresh interpreter per call).
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(REPO, "src", "scripts", "assembly", "utils", "mergeQualFilteredMates.py")

# Read ids as they appear after per-file quality filtering: most reads survive in both files,
# a few only in one (those become singletons).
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


def run_merge(hash_seed):
    """Run the script once on fresh copies of the fixture; return {output name: text}."""
    work = tempfile.mkdtemp(prefix="mergemates_")
    try:
        f1 = os.path.join(work, "s_hq_1.fastq")
        f2 = os.path.join(work, "s_hq_2.fastq")
        with open(f1, "w") as h:
            h.write(_fastq(_ids1(), 1))
        with open(f2, "w") as h:
            h.write(_fastq(_ids2(), 2))
        env = dict(os.environ, PYTHONHASHSEED=str(hash_seed))
        subprocess.run([sys.executable, SCRIPT, f1, f2], cwd=work, env=env, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        outputs = {}
        for name in ("s_hq_1.fastq", "s_hq_2.fastq", "s_hq_1.fastq_singletons.fastq"):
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

        singles = [l[1:] for l in out["s_hq_1.fastq_singletons.fastq"].splitlines()[0::4]]
        self.assertEqual(singles, ["read-%d/1" % i for i in sorted(ONLY_IN_1)]
                         + ["read-%d/2" % i for i in sorted(ONLY_IN_2)])


if __name__ == "__main__":
    unittest.main()
