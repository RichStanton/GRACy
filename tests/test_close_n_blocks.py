"""N blocks close together are merged before gap filling (#383).

GapFiller (v1.11; run on stage 3's scaffold across the central repeats, on stage 3's genome and on stage 6's) cuts 10 bases from each side of every N block. Measured on
Merlin, two blocks up to 20 bases apart lost the bases between them; 21 to 31 apart repeated up to 10
bases and left a stray N; 32 or more were handled correctly. One block was closed at least as often as
two. So before each GapFiller run, N blocks fewer than 50 bases apart are merged into one of the same
total length (the bases between become N), and logFile.log gets a line per merge.

- MergeCloseBlocks: nblocks.merge_close on strings; no tools.
- GapFill: assemblypipeline.gap_fill with a runner that records each command and the genome GapFiller
  is given; no tools.
- EveryRun: reads the source: the genome runs go through gap_fill; the centre scaffold's merges first and
  its merges reach logFile.log.
The real GapFiller is run by tests/harness/gapfiller_close_blocks.py (bwa and reads needed).
"""

import io
import os
import re
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UTILS = os.path.join(REPO, "src", "scripts", "utils")
PIPELINE = os.path.join(UTILS, "assemblypipeline.py")
sys.path.insert(0, UTILS)

try:
    import nblocks
    _NB_ERR = None
except Exception as exc:
    nblocks, _NB_ERR = None, exc

try:
    import assemblypipeline
    _IMPORT_ERR = None
except Exception as exc:  # Biopython absent
    assemblypipeline, _IMPORT_ERR = None, exc


@unittest.skipIf(nblocks is None, "nblocks: %s" % _NB_ERR)
class MergeCloseBlocks(unittest.TestCase):

    def test_the_limit_is_50_bases(self):
        self.assertEqual(nblocks.MIN_APART, 50)

    def test_blocks_2_bases_apart_become_one(self):
        seq, merges = nblocks.merge_close("ACGT" + "N" * 5 + "AC" + "N" * 8 + "TTGA")
        self.assertEqual(seq, "ACGT" + "N" * 15 + "TTGA")
        self.assertEqual(merges, [(5, 9, 12, 19, 2)])

    def test_blocks_1_base_apart_become_one(self):
        seq, _ = nblocks.merge_close("AA" + "NN" + "C" + "NN" + "AA")
        self.assertEqual(seq, "AA" + "N" * 5 + "AA")

    def test_blocks_49_bases_apart_become_one(self):
        seq, merges = nblocks.merge_close("A" * 60 + "N" * 3 + "C" * 49 + "N" * 3 + "G" * 60)
        self.assertEqual(seq, "A" * 60 + "N" * 55 + "G" * 60)
        self.assertEqual(merges, [(61, 63, 113, 115, 49)])

    def test_blocks_50_bases_apart_are_left_alone(self):
        given = "A" * 60 + "N" * 3 + "C" * 50 + "N" * 3 + "G" * 60
        self.assertEqual(nblocks.merge_close(given), (given, []))

    def test_three_blocks_in_a_row_become_one_with_a_merge_for_each_pair(self):
        seq, merges = nblocks.merge_close("AAAA" + "NN" + "CC" + "NN" + "GGG" + "NN" + "TTTT")
        self.assertEqual(seq, "AAAA" + "N" * 11 + "TTTT")
        self.assertEqual(merges, [(5, 6, 9, 10, 2), (9, 10, 14, 15, 3)])

    def test_blocks_at_the_genome_ends_merge_too(self):
        seq, merges = nblocks.merge_close("NN" + "ACG" + "NN" + "A" * 80 + "NN" + "T" + "N")
        self.assertEqual(seq, "N" * 7 + "A" * 80 + "N" * 4)
        self.assertEqual(merges, [(1, 2, 6, 7, 3), (88, 89, 91, 91, 1)])

    def test_a_genome_without_n_is_unchanged(self):
        self.assertEqual(nblocks.merge_close("ACGT" * 30), ("ACGT" * 30, []))

    def test_a_single_block_is_unchanged(self):
        given = "ACGT" * 10 + "N" * 20 + "ACGT" * 10
        self.assertEqual(nblocks.merge_close(given), (given, []))

    def test_lowercase_n_counts_as_a_block(self):
        seq, merges = nblocks.merge_close("acgt" + "nnn" + "ac" + "NNN" + "ttga")
        self.assertEqual(seq, "acgt" + "N" * 8 + "ttga")
        self.assertEqual(len(merges), 1)

    def test_the_length_never_changes(self):
        for apart in range(0, 60):
            given = "G" * 30 + "N" * 4 + "C" * apart + "N" * 6 + "G" * 30
            self.assertEqual(len(nblocks.merge_close(given)[0]), len(given), apart)

    def test_the_log_line_gives_both_blocks_and_the_distance(self):
        self.assertEqual(
            nblocks.log_line((230604, 230608, 230611, 230618, 2)),
            "N blocks at 230604-230608 and 230611-230618, 2 bases apart, joined into one before gap "
            "filling (GapFiller mishandles blocks this close)\n")


class Recorder:
    """A runner that records each command, and what the genome GapFiller is given holds when it runs. Its
    GapFiller hands the genome back unchanged, so gap_fill's check of the ends (#384) passes."""

    def __init__(self):
        self.calls, self.given = [], None

    def run(self, *argv, stdout=None):
        self.calls.append(argv)
        if any("GapFiller" in str(a) for a in argv):
            with open(argv[argv.index("-s") + 1]) as fh:
                self.given = fh.read()
            os.makedirs("standard_output", exist_ok=True)
            with open(os.path.join("standard_output", "standard_output.gapfilled.final.fa"), "w") as fh:
                fh.write(self.given)

    def argv(self, tool):
        return ["/usr/bin/" + tool]


@unittest.skipIf(assemblypipeline is None, "assemblypipeline: %s" % _IMPORT_ERR)
class GapFill(unittest.TestCase):

    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)

    def tearDown(self):
        os.chdir(self.old)
        self.tmp.cleanup()

    def fill(self, seq):
        with open("draft.fasta", "w") as fh:
            fh.write(">draft\n" + seq + "\n")
        runner, log = Recorder(), io.StringIO()
        assemblypipeline.gap_fill(runner, "/inst/", "draft.fasta", "350", "4", log)
        return runner, log.getvalue()

    def test_gapfiller_is_given_the_genome_with_close_blocks_merged(self):
        runner, _ = self.fill("ACGT" * 20 + "N" * 5 + "AC" + "N" * 8 + "ACGT" * 20)
        self.assertEqual("".join(runner.given.split("\n")[1:]), "ACGT" * 20 + "N" * 15 + "ACGT" * 20)

    def test_each_merge_is_logged(self):
        _, log = self.fill("ACGT" * 20 + "N" * 5 + "AC" + "N" * 8 + "ACGT" * 20)
        self.assertEqual(log, nblocks.log_line((81, 85, 88, 95, 2)))

    def test_nothing_is_logged_without_a_merge(self):
        runner, log = self.fill("ACGT" * 20 + "N" * 5 + "ACGT" * 20)
        self.assertEqual(log, "")
        self.assertEqual("".join(runner.given.split("\n")[1:]), "ACGT" * 20 + "N" * 5 + "ACGT" * 20)

    def test_gapfiller_runs_as_before(self):
        runner, _ = self.fill("ACGT" * 20 + "N" * 5 + "ACGT" * 20)
        self.assertEqual(runner.calls, [("perl", "/inst/src/scripts/assembly/utils/GapFiller", "-B", "/usr/bin/bwa",
                                         "-l", "gapfillerlib.txt", "-s", "draft.fasta", "-T", "4")])
        with open("gapfillerlib.txt") as fh:
            self.assertEqual(fh.read(), "lib1 bwa ../1_cleanReads/qualityFiltered_1.fq "
                                        "../1_cleanReads/qualityFiltered_2.fq 350 0.25 FR")


class EveryRun(unittest.TestCase):

    def setUp(self):
        with open(PIPELINE) as fh:
            self.src = fh.read()
        with open(os.path.join(REPO, "src", "scripts", "assembly", "utils", "createCenterScaffold.py")) as fh:
            self.centre = fh.read()

    def test_the_genome_runs_go_only_through_gap_fill(self):
        body = self.src.split("def gap_fill(", 1)
        self.assertEqual(len(body), 2, "gap_fill not defined")
        outside = body[0] + body[1].split("\ndef ", 1)[1]
        self.assertNotIn("GapFiller\"", outside)

    def test_stage_3_and_stage_6_each_call_it(self):
        calls = re.findall(r"gap_fill\(runner, installationDirectory, \"(\w+\.fasta)\"", self.src)
        self.assertEqual(calls, ["filledGenome.fasta", "newGenome2.fasta"])

    def test_the_centre_scaffold_has_no_gapfiller_run(self):
        # #391: its output was never read (the unfilled piece was spliced in), so the run, its N block
        # merge (#383) and its library file are gone; the whole-genome run gets the same gaps.
        for gone in ("GapFiller", "gapfillerlib", "nblocks"):
            with self.subTest(gone=gone):
                self.assertNotIn(gone, self.centre)

    def test_it_takes_no_insert_size(self):
        self.assertNotIn("insertSize", self.centre)
        self.assertRegex(self.src, r'runner\.run\("python3", "createCenterScaffold\.py", projectName, '
                                   r'installationDirectory, threads, s\.settings\.memory_gb\)')

    def test_the_pipeline_no_longer_copies_its_log_lines(self):
        self.assertNotIn("nblocks.LOG_START", self.src)
        self.assertNotIn("centre = runner.run(", self.src)


@unittest.skipIf(nblocks is None, "nblocks: %s" % _NB_ERR)
class MergeFile(unittest.TestCase):

    def test_every_record_is_merged_and_its_merges_returned(self):
        try:
            from Bio import SeqIO
        except ImportError:
            self.skipTest("Biopython absent")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "s.fasta")
            with open(path, "w") as fh:
                fh.write(">a\nACGTNNAC\nNNACGT\n>b\nACGT\n")
            self.assertEqual(nblocks.merge_file(path, SeqIO), [(5, 6, 9, 10, 2)])
            with open(path) as fh:
                self.assertEqual(fh.read(), ">a\nACGTNNNNNNACGT\n>b\nACGT\n")

    def test_a_named_sequence_is_named_in_the_line(self):
        self.assertEqual(
            nblocks.log_line((1, 2, 5, 6, 2), "the scaffold across the central repeats"),
            "N blocks at 1-2 and 5-6 of the scaffold across the central repeats, 2 bases apart, joined into "
            "one before gap filling (GapFiller mishandles blocks this close)\n")


if __name__ == "__main__":
    unittest.main()
