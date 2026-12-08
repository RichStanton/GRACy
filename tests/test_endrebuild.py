"""Stage 6 rebuilds a missing genome end from the fill reads when the assembly reads fail (#122).

`endrebuild.rebuild_end` is the retry, with the joiner and the fuser stubbed: the first attempt uses
the quality-filtered assembly reads, as before; only if it fails (no joined piece, or a joined piece
that can't be fused on) are the fill reads tried. Stdlib only, so these run in CI.
"""

import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import endrebuild  # noqa: E402

ASSEMBLY = ("../1_cleanReads/qualityFiltered_1.fq", "../1_cleanReads/qualityFiltered_2.fq")
FILL = ("/data/S_1.fastq", "/data/S_2.fastq")
GENOME = "ACGT" * 10


class Stubs:
    """A joiner giving `pieces[reads]` (None: no joined piece) and a fuser giving `fused[piece]`."""

    def __init__(self, pieces, fused):
        self.pieces, self.fused, self.joined, self.said = pieces, fused, [], []

    def join(self, reads):
        self.joined.append(reads)
        return self.pieces.get(reads)

    def fuse(self, piece):
        return self.fused.get(piece, "")

    def rebuild(self, end="5'", fill=FILL):
        return endrebuild.rebuild_end(end, GENOME, self.join, self.fuse, ASSEMBLY, fill, say=self.said.append)


class RebuildingAnEnd(unittest.TestCase):

    def test_the_assembly_reads_succeed_and_the_fill_reads_are_never_tried(self):
        stubs = Stubs({ASSEMBLY: "piece"}, {"piece": "NEW" + GENOME})
        self.assertEqual(stubs.rebuild(), ("NEW" + GENOME, "assembly"))
        self.assertEqual(stubs.joined, [ASSEMBLY])
        self.assertEqual(stubs.said, ["5' end successfully reconstructed!", "firstPortion successuffly joined!"])

    def test_no_joined_piece_and_the_fill_reads_are_tried(self):
        stubs = Stubs({FILL: "piece"}, {"piece": "NEW" + GENOME})
        self.assertEqual(stubs.rebuild(), ("NEW" + GENOME, "fill"))
        self.assertEqual(stubs.joined, [ASSEMBLY, FILL])
        self.assertEqual(stubs.said, ["5' end not reconstructed", "Retrying the 5' end with the fill reads",
                                      "5' end successfully reconstructed!", "firstPortion successuffly joined!"])

    def test_joined_but_not_fused_and_the_fill_reads_are_tried(self):
        stubs = Stubs({ASSEMBLY: "bad", FILL: "good"}, {"good": "NEW" + GENOME})
        self.assertEqual(stubs.rebuild(), ("NEW" + GENOME, "fill"))
        self.assertEqual(stubs.joined, [ASSEMBLY, FILL])
        self.assertEqual(stubs.said[:2], ["5' end successfully reconstructed!", "firstPortion not joined"])

    def test_no_fill_reads_no_retry(self):
        stubs = Stubs({}, {})
        self.assertEqual(stubs.rebuild(fill=None), (GENOME, None))
        self.assertEqual(stubs.joined, [ASSEMBLY])
        self.assertEqual(stubs.said, ["5' end not reconstructed"])

    def test_both_fail_and_the_end_is_left_as_it_is(self):
        stubs = Stubs({ASSEMBLY: "bad"}, {})
        self.assertEqual(stubs.rebuild(), (GENOME, None))
        self.assertEqual(stubs.joined, [ASSEMBLY, FILL])
        self.assertEqual(stubs.said, ["5' end successfully reconstructed!", "firstPortion not joined",
                                      "Retrying the 5' end with the fill reads", "5' end not reconstructed"])

    def test_a_fused_piece_of_ten_bases_or_fewer_is_not_joined(self):
        stubs = Stubs({ASSEMBLY: "piece"}, {"piece": "A" * 10})
        self.assertEqual(stubs.rebuild(fill=None), (GENOME, None))

    def test_the_3_prime_ends_own_messages(self):
        stubs = Stubs({ASSEMBLY: "piece"}, {"piece": GENOME + "NEW"})
        self.assertEqual(stubs.rebuild(end="3'"), (GENOME + "NEW", "assembly"))
        self.assertEqual(stubs.said, ["3' end successfully reconstructed!", "last portion successuffly joined!"])
        stubs = Stubs({}, {})
        stubs.rebuild(end="3'", fill=None)
        self.assertEqual(stubs.said, ["3' end not reconstructed"])


class TheStage6Command(unittest.TestCase):
    """Stage 6 passes completeGenome2.py the reads and threads it had hard-coded (behaviour-neutral:
    the quality-filtered assembly reads and 8 threads), plus the fill reads for the retry."""

    def setUp(self):
        import assemblypipeline
        self.pipeline = assemblypipeline

    def config(self, fill):
        class Config:
            read1_to_fill, read2_to_fill = fill
        return Config()

    def test_with_fill_reads(self):
        self.assertEqual(self.pipeline._complete_genome_command("/inst/", self.config(FILL)),
                         ["python3", "completeGenome2.py", "/inst/", "finalScaffold.fasta", "0",
                          ASSEMBLY[0], ASSEMBLY[1], FILL[0], FILL[1], "8"])

    def test_without_fill_reads(self):
        self.assertEqual(self.pipeline._complete_genome_command("/inst/", self.config((None, None)))[5:],
                         [ASSEMBLY[0], ASSEMBLY[1], "none", "none", "8"])

    def test_an_end_from_the_fill_reads_is_logged(self):
        folder = tempfile.mkdtemp()
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(folder)
        log = os.path.join(folder, "logFile.log")
        with open(log, "w") as logFile:
            self.pipeline._log_ends_from_fill(logFile)   # no file: nothing
            with open(endrebuild.FROM_FILL, "w") as fh:
                fh.write("5'\n3'\n")
            self.pipeline._log_ends_from_fill(logFile)
        with open(log) as fh:
            self.assertEqual(fh.read(), "5' end rebuilt from the fill reads (the assembly reads didn't reach it)\n"
                                        "3' end rebuilt from the fill reads (the assembly reads didn't reach it)\n")


if __name__ == "__main__":
    unittest.main()
