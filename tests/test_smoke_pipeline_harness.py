"""tests/harness/smoke_pipeline.py's own checks (#234): SNP calling against the sample's own genome
counts only calls outside the genome's repeats (a call whose flanking sequence occurs again in the
genome, on either strand, is a repeat copy's difference, not the sample's)."""

import os
import random
import sys
import tempfile
import unittest
from pathlib import Path

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tests", "harness"))

import smoke_pipeline as sp  # noqa: E402

COMP = str.maketrans("ACGT", "TGCA")


def random_seq(n, seed):
    rng = random.Random(seed)
    return "".join(rng.choice("ACGT") for _ in range(n))


class InRepeat(unittest.TestCase):

    def setUp(self):
        # unique(500) + repeat(200) + unique(500) + the repeat inverted + unique(500)
        self.repeat = random_seq(200, 1)
        self.genome = (random_seq(500, 2) + self.repeat + random_seq(500, 3)
                       + self.repeat.translate(COMP)[::-1] + random_seq(500, 4))

    def test_a_position_in_unique_sequence(self):
        self.assertFalse(sp.in_repeat(self.genome, 250))
        self.assertFalse(sp.in_repeat(self.genome, 1000))   # the second unique stretch: 701-1200

    def test_a_position_in_a_repeat_with_an_inverted_copy(self):
        self.assertTrue(sp.in_repeat(self.genome, 600))      # 1-based, inside the first copy
        self.assertTrue(sp.in_repeat(self.genome, 1300))     # inside the inverted copy: 1201-1400

    def test_a_direct_repeat(self):
        genome = random_seq(300, 5) + self.repeat + random_seq(300, 6) + self.repeat + random_seq(300, 7)
        self.assertTrue(sp.in_repeat(genome, 400))

    def test_the_calls_split_into_unique_and_repeat(self):
        calls = {(250, "A", "G"), (600, "C", "T")}
        unique, repeats = sp.split_by_repeats(calls, self.genome)
        self.assertEqual((unique, repeats), ({(250, "A", "G")}, {(600, "C", "T")}))


class TrimmedReadsCompared(unittest.TestCase):
    """--resume's comparison (#236): host removal reorders the pairs, and nothing else may differ."""

    PAIRS = [("AAAA", "CCCC"), ("GGGG", "TTTT"), ("ACGT", "TGCA")]

    def delivered(self, pairs):
        with tempfile.TemporaryDirectory() as out:
            folder = Path(out) / "1_readsFiltering"
            folder.mkdir()
            for mate in (0, 1):
                (folder / ("s1_nh_tr_%d.fastq" % (mate + 1))).write_text(
                    "".join("@r\n%s\n+\nIIII\n" % pair[mate] for pair in pairs))
            return sp.deliverables(Path(out))

    def test_another_order_is_the_same(self):
        self.assertEqual(self.delivered(self.PAIRS), self.delivered(self.PAIRS[::-1]))

    def test_a_lost_pair_differs(self):
        self.assertNotEqual(self.delivered(self.PAIRS), self.delivered(self.PAIRS[:2]))

    def test_mates_swapped_between_pairs_differ(self):
        swapped = [("AAAA", "TTTT"), ("GGGG", "CCCC"), ("ACGT", "TGCA")]
        self.assertNotEqual(self.delivered(self.PAIRS), self.delivered(swapped))


if __name__ == "__main__":
    unittest.main()
