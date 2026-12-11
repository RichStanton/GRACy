"""`bam_to_fastq` writes a BAM's read pairs as `<prefix>_1.fastq` and `<prefix>_2.fastq` (#200).

It replaced bam2fastq 1.1.0 (on its author's channel only) with samtools, and keeps what bam2fastq
wrote at GRACy's three sites: only complete pairs, named `<name>/1` and `<name>/2`, a reverse-strand
read turned back to its sequenced strand, QC-failed reads kept, and the aligned/unaligned filter
taken per read, so a pair with one mate aligned is in neither the aligned nor the unaligned reads.
Unlike bam2fastq it leaves out secondary and supplementary records (bam2fastq paired a secondary
with its primary). Runs the bundled samtools.
"""

import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
import toolrunner  # noqa: E402

SAMTOOLS = os.path.join(REPO, "src", toolrunner.TOOLS["samtools"][0], "bin", "samtools")

SEQ, QUAL = "AACCGGTTAC", "ABCDEFGHIJ"
RC_SEQ, RC_QUAL = "GTAACCGGTT", "JIHGFEDCBA"   # a reverse-strand read as it was sequenced


def _rec(name, flag, seq=SEQ, qual=QUAL):
    mapped = not flag & 4
    return "%s\t%d\t%s\t%s\t%s\t%s\t=\t10\t0\t%s\t%s\n" % (
        name, flag, "c" if mapped else "*", 10 if mapped else 0, 60 if mapped else 0,
        "10M" if mapped else "*", seq, qual)


SAM = "@HD\tVN:1.6\tSO:unsorted\n@SQ\tSN:c\tLN:100\n" + "".join([
    _rec("both", 99), _rec("both", 147),                    # a pair, both mates aligned
    _rec("both", 355, "TTTTTTTTTT"),                        # a secondary alignment of mate 1
    _rec("both", 2195, "GGGGGGGGGG"),                       # a supplementary one of mate 2
    _rec("one", 73), _rec("one", 133),                      # mate 1 aligned, mate 2 not
    _rec("none", 77), _rec("none", 141),                    # neither aligned
    _rec("single", 0),                                      # single-end
    _rec("lone", 65),                                       # a mate 1 whose mate 2 is missing
    _rec("qcfail", 611), _rec("qcfail", 659),               # aligned, failed QC
])


def fastq(*reads):
    return "".join("@%s\n%s\n+\n%s\n" % read for read in reads)


@unittest.skipUnless(os.path.exists(SAMTOOLS), "samtools not installed (%s)" % SAMTOOLS)
class BamToFastq(unittest.TestCase):

    def setUp(self):
        import bamfastq
        self.bam_to_fastq = bamfastq.bam_to_fastq
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old = os.getcwd()
        os.chdir(self.tmp.name)
        self.addCleanup(os.chdir, self.old)
        self.runner = toolrunner.ToolRunner(REPO + "/")
        with open("in.sam", "w") as f:
            f.write(SAM)
        self.runner.run("samtools", "view", "-b", "in.sam", stdout="in.bam")

    def pairs(self, prefix):
        with open(prefix + "_1.fastq") as f1, open(prefix + "_2.fastq") as f2:
            return f1.read(), f2.read()

    def test_all_reads(self):
        self.bam_to_fastq(self.runner, "in.bam", "reads")
        self.assertEqual(self.pairs("reads"), (
            fastq(("both/1", SEQ, QUAL), ("one/1", SEQ, QUAL), ("none/1", SEQ, QUAL), ("qcfail/1", SEQ, QUAL)),
            fastq(("both/2", RC_SEQ, RC_QUAL), ("one/2", SEQ, QUAL), ("none/2", SEQ, QUAL),
                  ("qcfail/2", RC_SEQ, RC_QUAL))))

    def test_aligned_reads(self):
        self.bam_to_fastq(self.runner, "in.bam", "aligned", which="aligned")
        self.assertEqual(self.pairs("aligned"), (
            fastq(("both/1", SEQ, QUAL), ("qcfail/1", SEQ, QUAL)),
            fastq(("both/2", RC_SEQ, RC_QUAL), ("qcfail/2", RC_SEQ, RC_QUAL))))

    def test_unaligned_reads(self):
        self.bam_to_fastq(self.runner, "in.bam", "unaligned", which="unaligned")
        self.assertEqual(self.pairs("unaligned"), (fastq(("none/1", SEQ, QUAL)), fastq(("none/2", SEQ, QUAL))))

    def test_leaves_only_the_two_files(self):
        self.bam_to_fastq(self.runner, "in.bam", "reads")
        self.assertEqual(sorted(os.listdir(".")), ["in.bam", "in.sam", "reads_1.fastq", "reads_2.fastq"])

    def test_an_unknown_filter_is_refused_before_anything_runs(self):
        with self.assertRaises(ValueError):
            self.bam_to_fastq(self.runner, "in.bam", "reads", which="mapped")
        self.assertFalse(os.path.exists("reads_1.fastq"))


if __name__ == "__main__":
    unittest.main()
