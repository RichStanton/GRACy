"""GapFiller's output is rejected if it changed the genome's first or last 1,000 bases (#384).

GapFiller (v1.11) mishandles a gap within a few hundred bases of the genome's start. Measured with the real
GapFiller on Merlin and three slices of the test reads (tests/harness/gapfiller_near_start.py), a 15-N gap
5 to 400 bases from the start never changed the bases before it, but 45 to 295 bases after it were lost; at
600 it was right. So after each of stage 3's and stage 6's runs, gap_fill checks that every stretch between
gaps in the genome's first and last 1,000 bases is still in the output, in order, less the 10 bases next to
each gap that GapFiller trims and rebuilds. If not, GapFiller's output is kept aside as
standard_output.gapfilled.final.fa.rejected, the genome as it was given goes forward with its gaps, and
logFile.log gets one line.

- WindowKept: gapends.ends_changed on strings; no tools.
- GapFill: assemblypipeline.gap_fill with a runner that writes a given output; no tools.
- EveryRun: reads the source: both genome runs carry forward what gap_fill returns.
The real GapFiller is run by tests/harness/gapfiller_near_start.py (bwa and reads needed).
"""

import io
import os
import random
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UTILS = os.path.join(REPO, "src", "scripts", "utils")
PIPELINE = os.path.join(UTILS, "assemblypipeline.py")
sys.path.insert(0, UTILS)

try:
    import gapends
    _GE_ERR = None
except Exception as exc:
    gapends, _GE_ERR = None, exc

try:
    import assemblypipeline
    _IMPORT_ERR = None
except Exception as exc:  # Biopython absent
    assemblypipeline, _IMPORT_ERR = None, exc

_rng = random.Random(384)
TRUTH = "".join(_rng.choice("ACGT") for _ in range(6000))   # a genome with no repeats to match by chance


def gap_at(seq, place, n=15):
    """`seq` with its bases from `place` (0-based) replaced by `n` N."""
    return seq[:place] + "N" * n + seq[place + n:]


@unittest.skipIf(gapends is None, "gapends: %s" % _GE_ERR)
class WindowKept(unittest.TestCase):

    def test_the_first_and_last_1000_bases_are_checked(self):
        self.assertEqual(gapends.WINDOW, 1000)

    def test_the_10_bases_gapfiller_trims_next_to_a_gap_are_left_out(self):
        self.assertEqual(gapends.TRIMMED, 10)

    def test_a_gap_filled_right_passes(self):
        self.assertIsNone(gapends.ends_changed(gap_at(TRUTH, 100), TRUTH))

    def test_a_gap_filled_longer_or_shorter_passes(self):
        given = gap_at(gap_at(TRUTH, 100), 5800)
        filled = TRUTH[:100] + "ACGTAC" + TRUTH[115:5800] + "T" * 30 + TRUTH[5815:]
        self.assertIsNone(gapends.ends_changed(given, filled))

    def test_bases_lost_after_a_gap_near_the_start_are_caught(self):
        # As measured: a gap 100 in, the 90 before it kept, then the genome resumes at 337.
        given = gap_at(TRUTH, 100)
        self.assertEqual(gapends.ends_changed(given, TRUTH[:90] + TRUTH[337:]), ("start", 126, 1000, 100))

    def test_bases_lost_after_a_gap_400_in_are_caught(self):
        given = gap_at(TRUTH, 400)
        self.assertEqual(gapends.ends_changed(given, TRUTH[:442] + TRUTH[487:]), ("start", 426, 1000, 400))

    def test_changed_first_bases_are_caught(self):
        given = gap_at(TRUTH, 600)
        self.assertEqual(gapends.ends_changed(given, "G" + TRUTH[1:]), ("start", 1, 590, 600))

    def test_lost_first_bases_are_caught(self):
        given = gap_at(TRUTH, 600)
        self.assertEqual(gapends.ends_changed(given, TRUTH[200:]), ("start", 1, 590, 600))

    def test_bases_lost_before_a_gap_near_the_end_are_caught(self):
        given = gap_at(TRUTH, 5900)        # 85 bases from the end
        filled = TRUTH[:5700] + TRUTH[5900:]
        self.assertEqual(gapends.ends_changed(given, filled), ("end", 5001, 5890, 85))

    def test_bases_lost_beyond_the_window_pass(self):
        given = gap_at(TRUTH, 1500)
        self.assertIsNone(gapends.ends_changed(given, TRUTH[:1500] + TRUTH[1800:]))

    def test_the_10_bases_either_side_of_a_gap_may_change(self):
        given = gap_at(TRUTH, 300)
        self.assertIsNone(gapends.ends_changed(given, TRUTH[:290] + TRUTH[300:]))
        self.assertIsNone(gapends.ends_changed(given, TRUTH[:290] + "G" * 40 + TRUTH[325:]))

    def test_the_11th_base_after_a_gap_is_checked(self):
        given = gap_at(TRUTH, 300)
        other = "C" if TRUTH[325] != "C" else "G"
        self.assertEqual(gapends.ends_changed(given, TRUTH[:325] + other + TRUTH[326:]), ("start", 326, 1000, 300))

    def test_a_stretch_no_longer_than_its_trimmed_bases_is_not_checked(self):
        given = TRUTH[:200] + "N" * 10 + TRUTH[210:230] + "N" * 10 + TRUTH[240:]
        self.assertIsNone(gapends.ends_changed(given, TRUTH[:190] + "C" * 60 + TRUTH[250:]))

    def test_stretches_out_of_order_are_caught(self):
        given = TRUTH[:200] + "N" * 10 + TRUTH[210:500] + "N" * 10 + TRUTH[510:]
        filled = TRUTH[:200] + TRUTH[510:800] + TRUTH[210:500] + TRUTH[800:]
        self.assertEqual(gapends.ends_changed(given, filled)[0], "start")

    def test_a_genome_starting_with_n_need_not_start_the_same(self):
        given = "N" * 20 + TRUTH[20:]
        self.assertIsNone(gapends.ends_changed(given, "GGGG" + TRUTH[30:]))

    def test_a_genome_ending_with_n_need_not_end_the_same(self):
        given = TRUTH[:-1] + "N"
        self.assertIsNone(gapends.ends_changed(given, TRUTH[:-11]))

    def test_case_is_ignored(self):
        self.assertIsNone(gapends.ends_changed(gap_at(TRUTH, 100).lower(), TRUTH))

    def test_a_genome_without_gaps_must_keep_its_first_and_last_1000_bases(self):
        self.assertIsNone(gapends.ends_changed(TRUTH, TRUTH))
        self.assertEqual(gapends.ends_changed(TRUTH, TRUTH[:2000] + "A" + TRUTH[2000:]), None)
        self.assertEqual(gapends.ends_changed(TRUTH, TRUTH[:-1]), ("end", 5001, 6000, None))

    def test_the_log_line_for_the_start(self):
        self.assertEqual(
            gapends.log_line(("start", 126, 1000, 100)),
            "GapFiller's output rejected: bases 126-1000 of the genome it was given aren't in it (a gap 100 "
            "bases from the start; GapFiller mishandles gaps this close). The genome before gap filling is "
            "kept.\n")

    def test_the_log_line_for_the_end(self):
        self.assertEqual(
            gapends.log_line(("end", 5001, 5890, 85)),
            "GapFiller's output rejected: bases 5001-5890 of the genome it was given aren't in it (a gap 85 "
            "bases from the end; GapFiller mishandles gaps this close). The genome before gap filling is "
            "kept.\n")

    def test_the_log_line_without_a_gap(self):
        self.assertEqual(
            gapends.log_line(("end", 5001, 6000, None)),
            "GapFiller's output rejected: bases 5001-6000 of the genome it was given aren't in it. The "
            "genome before gap filling is kept.\n")


class Writer:
    """A runner that, for GapFiller, writes `output` where GapFiller writes its result."""

    def __init__(self, output):
        self.output, self.calls = output, []

    def run(self, *argv, stdout=None):
        self.calls.append(argv)
        if any("GapFiller" in str(a) for a in argv):
            os.makedirs("standard_output", exist_ok=True)
            with open(assemblypipeline.GAPFILLER_OUTPUT, "w") as fh:
                fh.write(">scaffold1|size%d\n%s\n" % (len(self.output), self.output))

    def argv(self, tool):
        return ["/usr/bin/" + tool]


@unittest.skipIf(assemblypipeline is None or gapends is None, "assemblypipeline: %s" % _IMPORT_ERR)
class GapFill(unittest.TestCase):

    GIVEN = gap_at(TRUTH, 100)

    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        os.chdir(self.tmp.name)

    def tearDown(self):
        os.chdir(self.old)
        self.tmp.cleanup()

    def fill(self, output):
        with open("draft.fasta", "w") as fh:
            fh.write(">draft\n" + self.GIVEN + "\n")
        log = io.StringIO()
        result = assemblypipeline.gap_fill(Writer(output), "/inst/", "draft.fasta", "350", "4", log)
        return result, log.getvalue()

    def test_a_clean_output_goes_forward(self):
        result, log = self.fill(TRUTH)
        self.assertEqual(result, assemblypipeline.GAPFILLER_OUTPUT)
        self.assertEqual(log, "")
        self.assertFalse(os.path.exists(assemblypipeline.GAPFILLER_OUTPUT + ".rejected"))

    def test_a_damaged_output_is_rejected_and_the_given_genome_goes_forward(self):
        damaged = TRUTH[:90] + TRUTH[337:]
        result, log = self.fill(damaged)
        self.assertEqual(result, "draft.fasta")
        with open("draft.fasta") as fh:
            self.assertEqual("".join(fh.read().split("\n")[1:]), self.GIVEN)
        with open(assemblypipeline.GAPFILLER_OUTPUT + ".rejected") as fh:
            self.assertEqual("".join(fh.read().split("\n")[1:]), damaged)
        self.assertFalse(os.path.exists(assemblypipeline.GAPFILLER_OUTPUT))
        self.assertEqual(log, gapends.log_line(("start", 126, 1000, 100)))


class EveryRun(unittest.TestCase):

    def setUp(self):
        with open(PIPELINE) as fh:
            self.src = fh.read()

    def test_the_output_file_is_named_once(self):
        self.assertEqual(self.src.count("standard_output.gapfilled.final.fa"), 1)

    def test_stage_3_carries_forward_what_gap_fill_returns(self):
        self.assertRegex(self.src, r"shutil\.copy\(gap_fill\(runner, installationDirectory, \"filledGenome\.fasta\""
                                   r"[^\n]*\), \"\./finalScaffold\.fasta\"\)")

    def test_stage_6_carries_forward_what_gap_fill_returns(self):
        self.assertRegex(self.src, r"filled = gap_fill\(runner, installationDirectory, \"newGenome2\.fasta\"")
        self.assertRegex(self.src, r"if filled != \"newGenome2\.fasta\":\n\s+shutil\.copy\(filled, \"newGenome2\.fasta\"\)")


if __name__ == "__main__":
    unittest.main()
