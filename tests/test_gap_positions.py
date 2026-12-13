"""A gap left open is reported where it is in the delivered genome (#296).

`logFile.log` gave stage 5's positions. Stage 6 then rebuilds the genome's ends, which usually adds
sequence at the start: in the --missing-end smoke run the log said 117477-118511, and the gap was about
2,500 bases further on in the genome delivered. Stage 5's log line now only counts the gaps, and stage 6
gives their positions once the genome is delivered, found by the sequence on each side of the gap.
"""

import io
import os
import random
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
sys.path.insert(0, os.path.join(REPO, "tests"))

import gapreport  # noqa: E402
import test_pileupcap  # noqa: E402

assemblypipeline = test_pileupcap.assemblypipeline
BOTH = gapreport.BOTH_FAILED


def bases(n, seed):
    rng = random.Random(seed)
    return "".join(rng.choice("ACGT") for _ in range(n))


GENOME = bases(12000, 296)   # stage 5's: its gap is 5,001-6,000
GAP = "5001-6000 (%s)\n" % BOTH


class PlacingAGap(unittest.TestCase):

    def place(self, delivered, gaps=(GAP,), stage5=GENOME):
        return gapreport.delivered_positions(stage5, delivered, list(gaps))

    def test_no_change(self):
        self.assertEqual(self.place(GENOME), [GAP])

    def test_bases_added_at_the_start(self):
        self.assertEqual(self.place(bases(2508, 1) + GENOME), ["7509-8508 (%s)\n" % BOTH])

    def test_the_ends_of_the_gap_are_exact_when_its_length_changed(self):
        # GapFiller may shorten or lengthen a block of N
        self.assertEqual(self.place(GENOME[:5000] + "N" * 400 + GENOME[6000:]), ["5001-5400 (%s)\n" % BOTH])

    def test_several_gaps_each_with_its_reason(self):
        self.assertEqual(self.place("ACGT" + GENOME, (GAP, "8001-8100 (x)\n")),
                         ["5005-6004 (%s)\n" % BOTH, "8005-8104 (x)\n"])

    def test_case_does_not_matter(self):
        self.assertEqual(self.place(GENOME.lower()), [GAP])

    def test_a_corrected_base_beside_the_gap_is_stepped_over(self):
        changed = list(GENOME)
        for at in (4990, 6010):   # 0-based: within 100 bases of the gap, one on each side
            changed[at] = "A" if changed[at] != "A" else "C"
        self.assertEqual(self.place("ACGT" + "".join(changed)), ["5005-6004 (%s)\n" % BOTH])

    def test_a_side_that_matches_twice_is_stepped_over(self):
        # the 100 bases before the gap are also at the end of the genome delivered
        self.assertEqual(self.place("ACGT" + GENOME + GENOME[4900:5000]), ["5005-6004 (%s)\n" % BOTH])

    def test_a_side_of_n_is_never_matched(self):
        stage5 = GENOME[:4900] + "N" * 100 + GENOME[5000:]
        delivered = "ACGT" + bases(4900, 2) + "N" * 100 + GENOME[5000:]   # one block of exactly 100 N
        self.assertEqual(self.place(delivered, stage5=stage5), ["about 5005-6004 (%s)\n" % BOTH])

    def test_a_replaced_end_gives_an_approximate_position(self):
        gap = "1501-2500 (%s)\n" % gapreport.NEAR_END
        self.assertEqual(self.place(bases(1900, 3) + GENOME[1500:], (gap,)),
                         ["about 1901-2900 (%s)\n" % gapreport.NEAR_END])   # the start replaced
        gap = "10501-11000 (%s)\n" % gapreport.NEAR_END
        self.assertEqual(self.place("ACGT" + GENOME[:11000] + bases(700, 4), (gap,)),
                         ["about 10505-11004 (%s)\n" % gapreport.NEAR_END])   # the end replaced

    def test_an_approximate_position_stays_inside_the_genome(self):
        self.assertEqual(self.place(GENOME[5800:]), ["about 1-200 (%s)\n" % BOTH])
        self.assertEqual(self.place(GENOME[:5300]), ["about 5001-5300 (%s)\n" % BOTH])

    def test_a_gap_at_the_first_or_last_base(self):
        self.assertEqual(self.place("ACGT" + GENOME, ("1-400 (x)\n", "11801-12000 (y)\n")),
                         ["about 5-404 (x)\n", "about 11805-12004 (y)\n"])

    def test_neither_side_found(self):
        self.assertEqual(self.place(bases(12000, 5)),
                         ["position not found in the delivered genome; 5001-6000 in "
                          "5_refineAssembly/finalScaffold.fasta (%s)\n" % BOTH])

    def test_sides_in_the_wrong_order(self):
        [line] = self.place(GENOME[6000:] + GENOME[:5000])
        self.assertTrue(line.startswith("position not found in the delivered genome; 5001-6000 in "), line)

    def test_no_side_is_looked_for_more_than_3000_bases_out(self):
        def changed_to(out):   # every base within `out` of the gap replaced
            return GENOME[:5000 - out] + bases(1000 + 2 * out, 6) + GENOME[6000 + out:]
        self.assertEqual(self.place(changed_to(2900)), [GAP])
        self.assertTrue(self.place(changed_to(2901))[0].startswith("position not found"))

    def test_a_line_it_cannot_read_is_still_listed(self):
        self.assertEqual(self.place(GENOME, ("edited by hand\n", GAP)),
                         ["position not found in the delivered genome; edited by hand\n", GAP])


class TheLog(unittest.TestCase):

    def test_stage_5_counts_the_gaps_and_says_where_they_are_listed(self):
        self.assertEqual(gapreport.stage5_line(1),
                         "1 gap left open (listed in 5_refineAssembly/notRefined.txt, with positions in that "
                         "folder's finalScaffold.fasta)\n")
        self.assertTrue(gapreport.stage5_line(3).startswith("3 gaps left open ("))

    def test_stage_6_heads_the_positions_with_the_genome_they_belong_to(self):
        self.assertEqual(gapreport.warning_lines("merlin_genome.fasta", [GAP]),
                         ["WARNING! 1 gap left open. Positions in merlin_genome.fasta:\n", GAP])
        self.assertEqual(gapreport.warning_lines("merlin_genome.fasta", []), [])


class DeliveringRunner(test_pileupcap.FakeRunner):
    """Runs nothing, but bcftools writes the genome stage 6 delivers."""

    def __init__(self, delivered):
        super().__init__([5])
        self.delivered = delivered

    def run(self, tool, *args, stdout=None, **kwargs):
        super().run(tool, *args, stdout=stdout, **kwargs)
        if tool == "bcftools":
            with open(stdout, "w") as fh:
                fh.write(">finalScaffold_p\n%s\n" % self.delivered)
        return ""


@unittest.skipUnless(assemblypipeline is not None, "assemblypipeline not importable")
class StageSix(unittest.TestCase):
    """The real stage with its tools faked, on the folder stage 5 left."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="gaps296_")
        self.addCleanup(shutil.rmtree, self.dir)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.dir)
        os.makedirs("5_refineAssembly")
        os.makedirs("1_cleanReads")
        with open("5_refineAssembly/finalScaffold.fasta", "w") as fh:
            fh.write(">finalScaffold\n" + GENOME)

    def stage6(self, gaps, warnings=()):
        if gaps is not None:
            with open("5_refineAssembly/notRefined.txt", "w") as fh:
                fh.write(gaps)
        self.ctx = SimpleNamespace(stage=None, genome=None, warnings=list(warnings))
        log = io.StringIO()
        s = SimpleNamespace(
            config=SimpleNamespace(second_consensus=True, read1_to_fill=None, read2_to_fill=None), ctx=self.ctx,
            log=lambda *a: None, runner=DeliveringRunner(bases(2508, 1) + GENOME), logFile=log, projectName="p",
            installationDirectory=REPO + "/", threads="1", batch_dir=self.dir)
        assemblypipeline._final_consensus(s)
        return log.getvalue()

    def gap_warnings(self):
        return [w for w in self.ctx.warnings if "left open" in w]

    def test_run_alone_it_gives_the_positions_and_the_summary_warning(self):
        text = self.stage6(GAP)
        self.assertIn("WARNING! 1 gap left open. Positions in p_genome.fasta:\n7509-8508 (%s)\n\n" % BOTH, text)
        self.assertEqual(self.gap_warnings(), ["1 gap left open"])

    def test_after_stage_5_the_warning_is_counted_once(self):
        self.stage6(GAP, warnings=["1 gap left open"])
        self.assertEqual(self.gap_warnings(), ["1 gap left open"])

    def test_no_gaps_or_no_list_says_nothing(self):
        for gaps in (None, ""):
            with self.subTest(gaps=gaps):
                self.assertNotIn("left open", self.stage6(gaps))
                self.assertEqual(self.gap_warnings(), [])

    def test_stage_5s_list_is_unchanged(self):
        self.stage6(GAP)
        with open("5_refineAssembly/notRefined.txt") as fh:
            self.assertEqual(fh.read(), GAP)


if __name__ == "__main__":
    unittest.main()
