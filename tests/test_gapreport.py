"""Stage 5's not-closed report lines (src/scripts/utils/gapreport.py), #102.

Before #102 a joined piece of 1,600 bp or less was silently dropped: the gap stayed open, but
`notRefined.txt` (and so `logFile.log`) didn't list it, and the terminal
said the joiner "was successful". Decided on #102: keep the 1,600 bp cut-off, don't fall back to
the other joiner (#111), and report the gap, naming the joiner that made the piece. #99's line for
a gap both joiners failed on is built by the same helper and must not change.

#103 added the near-end rules. #112 added `splice`: a piece is used only if its ends lie in their
flanks. Before, each end was looked for anywhere in the genome and the result wasn't checked, so an
end not found scrambled the genome, and one found in a repeat copy deleted or duplicated sequence.

No current dataset produces a short or misplaced joined piece, so the reporting is tested here and a
guard checks that stage 5 uses the helpers; the coverage-gap smoke test (#58) covers the rest.
"""

import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gapreport  # noqa: E402
from test_assembly_migrated_stages import ASSEMBLY, stage_lines  # noqa: E402


class TooShortReason(unittest.TestCase):

    def test_a_piece_of_1600_bp_is_too_short(self):
        self.assertEqual(gapreport.too_short_reason(1600, "joinScaffolds_careful.py"),
                         "joinScaffolds_careful.py's joined piece is 1600 bp, too short to use")

    def test_a_piece_of_1601_bp_is_used(self):
        self.assertIsNone(gapreport.too_short_reason(1601, "joinScaffolds_careful.py"))

    def test_a_much_shorter_piece_is_too_short(self):
        self.assertEqual(gapreport.too_short_reason(0, "joinScaffolds.py"),
                         "joinScaffolds.py's joined piece is 0 bp, too short to use")

    def test_names_the_joiner_that_made_the_piece(self):
        self.assertIn("joinScaffolds.py's", gapreport.too_short_reason(900, "joinScaffolds.py"))
        self.assertNotIn("careful", gapreport.too_short_reason(900, "joinScaffolds.py"))

    def test_the_cut_off_is_1600_bp(self):
        self.assertEqual(gapreport.MIN_JOINED_PIECE, 1601)


class GapsWarning(unittest.TestCase):
    """The batch summary's phrase for a sample's gaps left open (#123)."""

    def test_one_gap(self):
        self.assertEqual(gapreport.gaps_warning(1), "1 gap left open")

    def test_several_gaps(self):
        self.assertEqual(gapreport.gaps_warning(2), "2 gaps left open")
        self.assertEqual(gapreport.gaps_warning(12), "12 gaps left open")


class NotClosedLine(unittest.TestCase):

    def test_too_short_line(self):
        reason = gapreport.too_short_reason(1200, "joinScaffolds_careful.py")
        self.assertEqual(gapreport.not_closed_line("58741", "59770", reason),
                         "58741-59770 (joinScaffolds_careful.py's joined piece is 1200 bp, too short to use)\n")

    def test_both_failed_line_is_unchanged_from_99(self):
        # The coverage-gap golden run reports window B with exactly this line (#58, #99).
        self.assertEqual(gapreport.not_closed_line("118752", "119779", gapreport.BOTH_FAILED),
                         "118752-119779 (joinScaffolds_careful.py and joinScaffolds.py both failed)\n")

    def test_accepts_ints(self):
        self.assertEqual(gapreport.not_closed_line(1, 2, "x"), "1-2 (x)\n")


class NearEnd(unittest.TestCase):
    """#103: a gap within 3 kb of a genome end isn't tried (the joiners take a 1 kb flank 500 bp out
    on each side) but is reported. The boundaries are those of stage 5's check before #103: a gap
    is tried only if it starts after 3,000 and ends before length - 3,000."""

    LENGTH = 235000

    def test_a_gap_starting_at_3000_is_near_the_start(self):
        self.assertTrue(gapreport.near_end(3000, 4000, self.LENGTH))

    def test_a_gap_starting_at_3001_is_not(self):
        self.assertFalse(gapreport.near_end(3001, 4000, self.LENGTH))

    def test_a_gap_ending_at_length_minus_3000_is_near_the_end(self):
        self.assertTrue(gapreport.near_end(230000, self.LENGTH - 3000, self.LENGTH))

    def test_a_gap_ending_one_base_earlier_is_not(self):
        self.assertFalse(gapreport.near_end(230000, self.LENGTH - 3001, self.LENGTH))

    def test_a_gap_from_the_first_base_is_near_the_start_however_long(self):
        self.assertTrue(gapreport.near_end(1, 5000, self.LENGTH))

    def test_a_gap_in_the_middle_is_not(self):
        self.assertFalse(gapreport.near_end(60000, 61000, self.LENGTH))

    def test_the_margin_is_3_kb(self):
        self.assertEqual(gapreport.END_MARGIN, 3000)

    def test_a_short_stretch_at_the_first_base_is_an_edge_taper(self):
        # the coverage-gap run's genome: depth 2, 2, 4 at bases 1-3 (#103)
        self.assertTrue(gapreport.edge_taper(1, 3, self.LENGTH))

    def test_a_short_stretch_at_the_last_base_is_an_edge_taper(self):
        self.assertTrue(gapreport.edge_taper(self.LENGTH - 3, self.LENGTH, self.LENGTH))

    def test_an_edge_stretch_of_100_bp_is_not(self):
        self.assertTrue(gapreport.edge_taper(1, 99, self.LENGTH))
        self.assertFalse(gapreport.edge_taper(1, 100, self.LENGTH))
        self.assertFalse(gapreport.edge_taper(self.LENGTH - 99, self.LENGTH, self.LENGTH))

    def test_a_short_gap_not_touching_an_end_is_not(self):
        self.assertFalse(gapreport.edge_taper(2, 5, self.LENGTH))
        self.assertFalse(gapreport.edge_taper(60000, 60010, self.LENGTH))

    def test_near_end_line(self):
        self.assertEqual(gapreport.not_closed_line(1501, 2500, gapreport.NEAR_END),
                         "1501-2500 (within 3 kb of a genome end, not tried)\n")


def random_seq(n, seed):
    import random
    rng = random.Random(seed)
    return "".join(rng.choice("ACGT") for _ in range(n))


def old_splice(reference, newBit):
    """Stage 5's splice before #112, verbatim."""
    return reference[:reference.find(newBit[:100])]+newBit+reference[reference.find(newBit[-100:])+100:]


class Splice(unittest.TestCase):
    """#112: a joined piece is used only if its first 100 bp begin inside the left flank and its
    last 100 bp end inside the right flank. Stage 5's flanks are genome positions start-1500 to
    start-501 and end+500 to end+1499 (1-based), as extractSeqByRange.py cuts them."""

    START, END = 10001, 11000
    JOINER = "joinScaffolds_careful.py"

    def setUp(self):
        self.genome = random_seq(20000, 112)
        self.new = random_seq(1000, 1120)            # the sample's sequence across the gap
        # a correct piece: left flank to right flank, with new sequence where the gap was
        self.piece = (self.genome[self.START - 1501:self.START - 1] + self.new
                      + self.genome[self.END:self.END + 1499])

    def splice(self, genome=None, piece=None):
        return gapreport.splice(genome or self.genome, piece or self.piece, self.START, self.END, self.JOINER)

    def test_a_correct_piece_is_spliced_in_as_before(self):
        spliced, reason = self.splice()
        self.assertIsNone(reason)
        self.assertEqual(spliced, old_splice(self.genome, self.piece))
        self.assertEqual(spliced, self.genome[:self.START - 1] + self.new + self.genome[self.END:])

    def test_a_piece_starting_later_in_the_left_flank_is_used(self):
        # the joiner's sequence may not start at the flank's first base
        piece = self.piece[600:]
        spliced, reason = self.splice(piece=piece)
        self.assertIsNone(reason)
        self.assertEqual(spliced, old_splice(self.genome, piece))

    def test_a_piece_whose_start_is_not_in_the_left_flank_is_refused(self):
        piece = random_seq(100, 1) + self.piece[100:]
        self.assertEqual(self.splice(piece=piece),
                         (None, "joinScaffolds_careful.py's joined piece doesn't start in the left flank, not used"))

    def test_a_piece_starting_before_the_left_flank_is_refused(self):
        piece = self.genome[self.START - 1700:self.START - 1501] + self.piece
        self.assertEqual(self.splice(piece=piece)[1],
                         "joinScaffolds_careful.py's joined piece doesn't start in the left flank, not used")

    def test_a_piece_whose_end_is_not_in_the_right_flank_is_refused(self):
        piece = self.piece[:-100] + random_seq(100, 2)
        self.assertEqual(self.splice(piece=piece),
                         (None, "joinScaffolds_careful.py's joined piece doesn't end in the right flank, not used"))

    def test_a_piece_running_past_the_right_flank_is_refused(self):
        piece = self.piece + self.genome[self.END + 1499:self.END + 1700]
        self.assertEqual(self.splice(piece=piece)[1],
                         "joinScaffolds_careful.py's joined piece doesn't end in the right flank, not used")

    def test_a_piece_fitting_neither_flank_is_refused(self):
        piece = random_seq(3000, 3)
        self.assertEqual(self.splice(piece=piece)[1],
                         "joinScaffolds_careful.py's joined piece neither starts nor ends in its flanks, not used")

    def test_names_the_joiner(self):
        piece = random_seq(3000, 3)
        reason = gapreport.splice(self.genome, piece, self.START, self.END, "joinScaffolds.py")[1]
        self.assertTrue(reason.startswith("joinScaffolds.py's joined piece"), reason)

    def test_an_end_also_found_in_a_repeat_copy_is_spliced_at_its_flank(self):
        # the piece's first 100 bp also occur at 2,001-2,100, as in a repeat. The old splice used
        # that earlier copy and deleted everything from there to the gap.
        genome = self.genome[:2000] + self.piece[:100] + self.genome[2100:]
        piece = genome[self.START - 1501:self.START - 1] + self.new + genome[self.END:self.END + 1499]
        old = old_splice(genome, piece)
        self.assertEqual(old, genome[:2000] + piece + genome[self.END + 1499:])   # 2,001-8,500 lost
        spliced, reason = gapreport.splice(genome, piece, self.START, self.END, self.JOINER)
        self.assertIsNone(reason)
        self.assertEqual(spliced, genome[:self.START - 1] + self.new + genome[self.END:])

    def test_accepts_coordinates_as_text(self):
        # stage 5 has the gap's coordinates as fields of Nranges_smooth.txt
        spliced, reason = gapreport.splice(self.genome, self.piece, str(self.START), str(self.END), self.JOINER)
        self.assertIsNone(reason)


class Stage5UsesTheHelper(unittest.TestCase):

    def setUp(self):
        self.text = "\n".join(l for _, l in stage_lines(ASSEMBLY, 5))

    def test_imports_the_helper(self):
        self.assertIn("import gapreport", open(ASSEMBLY).read())

    def test_both_failed_line_comes_from_the_helper(self):
        self.assertIn("gapreport.BOTH_FAILED", self.text)
        self.assertNotIn('" (joinScaffolds_careful.py and joinScaffolds.py both failed)', self.text)

    def test_a_too_short_piece_is_reported(self):
        self.assertIn("gapreport.too_short_reason(len(newBit)", self.text)
        self.assertIn('log("Joined piece too short', self.text)

    def test_the_cut_off_is_not_hard_coded(self):
        self.assertNotIn("len(newBit) > 1600", self.text)

    def test_a_near_end_gap_is_reported_not_tried(self):
        # #103: the 3 kb rule is applied here only, through the helper, and a skipped gap is reported.
        self.assertIn("gapreport.near_end(int(fields[0]), int(fields[1]), len(reference))", self.text)
        self.assertIn("gapreport.not_closed_line(fields[0], fields[1], gapreport.NEAR_END)", self.text)
        self.assertIn('log("Within 3 kb of a genome end, not tried: range "', self.text)

    def test_an_edge_taper_is_skipped_before_the_near_end_report(self):
        # #103: every genome thins out over its first and last few bases; that isn't reported
        taper = self.text.find("gapreport.edge_taper(int(fields[0]), int(fields[1]), len(reference))")
        near = self.text.find("gapreport.near_end(int(fields[0]), int(fields[1]), len(reference))")
        self.assertNotEqual(taper, -1)
        self.assertLess(taper, near)
        self.assertIn('log("Edge of the genome, not a gap: range "', self.text)

    def test_a_gap_starting_in_the_first_50_bp_is_not_skipped(self):
        # Ranges up to previousEnd + 50 are skipped; starting previousEnd at 0 skipped any gap
        # starting at 1-50, such as an uncovered start, before it could be reported (#103).
        self.assertNotIn("previousEnd.append(0)", self.text)
        self.assertIn("previousEnd.append(-51)", self.text)

    def test_the_end_margin_is_not_hard_coded(self):
        self.assertNotIn(">3000", self.text.replace(" ", ""))
        self.assertNotIn("-3000)", self.text.replace(" ", ""))

    def test_the_splice_checks_the_piece_s_ends(self):
        # #112: the splice used to take the first match of each end anywhere in the genome
        self.assertNotIn("reference.find(newBit", self.text)
        self.assertIn("gapreport.splice(reference, newBit, fields[0], fields[1], joiner)", self.text)
        self.assertIn('log("Joined piece doesn\'t fit its flanks, not used on range "', self.text)

    def test_length_is_checked_before_the_ends(self):
        self.assertLess(self.text.find("gapreport.too_short_reason(len(newBit)"),
                        self.text.find("gapreport.splice("))

    def test_gaps_left_open_go_to_the_batch_summary(self):
        # #123: counted as logFile.log's line is written; stage 6 gives the positions (#296)
        warning = self.text.index("logFile.write(gapreport.stage5_line(len(noRef)))")
        self.assertNotIn("for line in noRef", self.text)
        self.assertIn("ctx.warnings.append(gapreport.gaps_warning(len(noRef)))",
                      self.text[warning - 300:warning + 300])

    def test_every_not_closed_line_comes_from_the_helper(self):
        writes = [l.strip() for l in self.text.split("\n") if "notRefined.write(" in l]
        self.assertTrue(writes)
        for w in writes:
            with self.subTest(write=w):
                self.assertIn("gapreport.not_closed_line(", w)


if __name__ == "__main__":
    unittest.main()
