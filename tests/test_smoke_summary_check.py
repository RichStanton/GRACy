"""#123: every assembly smoke run checks what batch_summary.txt says about the sample's warnings.

The coverage-gap run leaves window B open, so merlin completes with the warnings
"1 gap left open" and "1,NNN bases (0.N%) covered by fewer than 10 reads" (#297); the
--missing-end run has the same since #122 (its 5' end is rebuilt from the fill reads). The plain, variant and failover runs have no warnings,
so their summary must read as before #123 (no "with warnings").
"""

import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("smoke_assembly", str(REPO / "tests" / "harness" / "smoke_assembly.py"))
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)

CLEAN = "1 of 1 samples completed.\n"
GAP = ("1 of 1 samples completed, 1 with warnings.\nCompleted with warnings:\n"
       "  merlin: 1 gap left open; 1,210 bases (0.5%) covered by fewer than 10 reads (see /r/merlin/logFile.log)\n")
MISSING = ("1 of 1 samples completed, 1 with warnings.\nCompleted with warnings:\n"
           "  merlin: 1 gap left open; 5' missing end, about 2,500 bp; 1,210 bases (0.5%) "
           "covered by fewer than 10 reads (see /r/merlin/logFile.log)\n")


class SummaryCheck(unittest.TestCase):

    def setUp(self):
        self.run_dir = Path(tempfile.mkdtemp(prefix="summary_check_"))
        self.addCleanup(shutil.rmtree, str(self.run_dir))

    def check(self, text, expected):
        (self.run_dir / "batch_summary.txt").write_text(text)
        return h.check_summary(self.run_dir, expected)

    def test_a_clean_run_expects_no_warnings(self):
        self.assertEqual(self.check(CLEAN, None), [])

    def test_a_clean_run_with_warnings_fails(self):
        problems = self.check(GAP, None)
        self.assertTrue(problems and "1 gap left open" in problems[0], problems)

    def test_the_coverage_gap_run_expects_one_gap(self):
        self.assertEqual(self.check(GAP, h.SUMMARY_GAP), [])

    def test_the_coverage_gap_run_without_its_warning_fails(self):
        problems = self.check(CLEAN, h.SUMMARY_GAP)
        self.assertTrue(problems and "Completed with warnings" in problems[0], problems)

    def test_the_coverage_gap_run_with_a_missing_end_too_fails(self):
        self.assertTrue(self.check(MISSING, h.SUMMARY_GAP))

    def test_the_missing_end_run_expects_one_gap_and_no_missing_end(self):
        # #122: the 5' end is rebuilt from the fill reads, so only window B's gap is left.
        self.assertEqual(self.check(GAP, h.SUMMARY_MISSING_END), [])
        self.assertTrue(self.check(MISSING, h.SUMMARY_MISSING_END))

    def test_a_failover_run_keeps_its_failed_section_and_has_no_warnings(self):
        text = ("1 of 2 samples completed.\nFailed:\n"
                "  badsample: ValueError: x in stage input check (see /r/badsample/FAILED)\n")
        self.assertEqual(self.check(text, None), [])

    def test_a_missing_summary_fails(self):
        self.assertTrue(h.check_summary(self.run_dir, None))


if __name__ == "__main__":
    unittest.main()
