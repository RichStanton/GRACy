"""Reads-filtering summaryTable.txt percentages are rounded, not cut to 4 characters (#75).

The module wrote every percentage as str(value)[:4]: 99.99 -> "99.9" (truncated), 100.0 -> "100.",
and a small value garbled through scientific notation (3/235646 -> 1.273e-05 -> "1.27"). The
"Percentage of bases covered" rows were also a fraction (0.95), not 0-100 like the other rows.

- FormatPercent: percent.format_percent(part, whole), two decimals, rounded half up exactly
  (computed on the counts, so 19999/20000 = 99.995 really rounds up). No deps.
- SourceGuard: readsFilteringQt.py has no [:4] cuts left and every Percentage row goes through
  format_percent, the breadth rows against HCMV_GENOME_SIZE. Since #76 the three Merlin alignments
  share one helper, whose mapping percentage divides by the aligned reads' own count. No deps.
"""

import os
import re
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
MODULE = os.path.join(REPO, "src", "scripts", "utils", "readsfilteringpipeline.py")  # moved from the window (#133)

import percent  # noqa: E402


class FormatPercent(unittest.TestCase):

    def test_values(self):
        cases = [
            ((1, 2), "50.00"),
            ((19999, 20000), "100.00"),          # 99.995 rounds up, not "99.9"
            ((19998, 20000), "99.99"),
            ((9999, 100000), "10.00"),           # 9.999 rounds up
            ((10, 10), "100.00"),                # was "100."
            ((3, 235646), "0.00"),               # was "1.27" (1.273e-05 cut)
            ((30, 235646), "0.01"),
            ((0, 5), "0.00"),
            ((225981.0, 235646.0), "95.90"),     # the smoke run's breadth, was "0.95"
            ((12345.0, 24690.0), "50.00"),       # counts arrive as floats (lineCount/2)
        ]
        for (part, whole), want in cases:
            with self.subTest(part=part, whole=whole):
                self.assertEqual(percent.format_percent(part, whole), want)

    def test_zero_total_raises(self):
        # As before (str(x*100/0) raised): the sample fails rather than reporting a made-up value.
        with self.assertRaises(ZeroDivisionError):
            percent.format_percent(1, 0)


class SourceGuard(unittest.TestCase):

    def setUp(self):
        self.src = open(MODULE).read()

    def test_no_four_character_cuts(self):
        self.assertEqual(re.findall(r".*\[:4\].*", self.src), [])

    def test_percentage_rows_use_format_percent(self):
        calls = re.findall(r"format_percent\(([^)]*)\)", self.src)
        self.assertEqual(sorted(c.replace(" ", "") for c in calls), sorted(
            ["s.numberOfReads,s.originalReadsNumber"]   # one call for the three steps (_count_left, #289)
            + ["readsMapping,readsNumber"]
            + ["breadthValue,HCMV_GENOME_SIZE"]))


if __name__ == "__main__":
    unittest.main()
