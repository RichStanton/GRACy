"""Stage 5's not-closed report lines (src/scripts/utils/gapreport.py), #102.

Before #102 a joined piece of 1,600 bp or less was silently dropped: the gap stayed open, but
`notRefined.txt` (and so `logFile.log`'s "not closed" warning) didn't list it, and the terminal
said the joiner "was successful". Decided on #102: keep the 1,600 bp cut-off, don't fall back to
the other joiner (#111), and report the gap, naming the joiner that made the piece. #99's line for
a gap both joiners failed on is built by the same helper and must not change.

No current dataset produces a short joined piece, so the reporting is tested here and a guard
checks that stage 5 uses the helper; the coverage-gap smoke test (#58) covers the rest.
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
        self.assertIn('print("Joined piece too short', self.text)

    def test_the_cut_off_is_not_hard_coded(self):
        self.assertNotIn("len(newBit) > 1600", self.text)

    def test_every_not_closed_line_comes_from_the_helper(self):
        writes = [l.strip() for l in self.text.split("\n") if "notRefined.write(" in l]
        self.assertTrue(writes)
        for w in writes:
            with self.subTest(write=w):
                self.assertIn("gapreport.not_closed_line(", w)


if __name__ == "__main__":
    unittest.main()
