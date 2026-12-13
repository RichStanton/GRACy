"""The assembly smoke runs' check of the low-coverage list and the masked genome (#297)."""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests" / "harness"))

import smoke_assembly as h  # noqa: E402


class Check(unittest.TestCase):

    PLAIN = "ACGTTGCA" * 100
    GAPPED = PLAIN[:400] + "N" * 100 + PLAIN[500:]

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="low_check_"))
        self.addCleanup(shutil.rmtree, str(self.dir))

    def check(self, genome, stretches, masked=None, ref=None):
        if masked is None:
            masked = genome
            for start, end in stretches:
                masked = masked[:start] + "N" * (end - start) + masked[end:]
        (self.dir / "merlin_lowCoverage.bed").write_text("".join("g\t%d\t%d\t0\n" % s for s in stretches))
        (self.dir / "merlin_genome_masked.fasta").write_text(">g_masked\n%s\n" % masked)
        return h.check_low_coverage(self.dir, genome, ref=ref)[0]

    def test_a_plain_run_lists_nothing(self):
        self.assertEqual(self.check(self.PLAIN, []), [])
        self.assertTrue(any("cover every base" in p for p in self.check(self.PLAIN, [(5, 9)])))

    def test_a_run_with_window_b_lists_it_alone(self):
        self.assertEqual(self.check(self.GAPPED, [(390, 510)], ref=self.PLAIN), [])
        for stretches in ([], [(450, 510)], [(100, 150), (390, 510)]):   # none, part of it, window A too
            with self.subTest(stretches=stretches):
                self.assertTrue(any("window B alone" in p for p in self.check(self.GAPPED, stretches, ref=self.PLAIN)))

    def test_the_masked_copy_must_match_the_list(self):
        self.assertTrue(any("as N" in p for p in self.check(self.GAPPED, [(390, 510)], masked=self.GAPPED, ref=self.PLAIN)))

    def test_a_missing_file_fails(self):
        self.assertIn("merlin_lowCoverage.bed", h.check_low_coverage(self.dir, self.PLAIN)[0][0])


if __name__ == "__main__":
    unittest.main()
