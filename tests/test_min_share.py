"""The minimum genotype share is the smallest share an ID card reports (#292).

The window's "Minimum genotype frequency" was multiplied by the sample's average coverage, and a genotype
needed that many matching reads. The share it stood for so changed with the depth: the same mixture
kept a genotype at one depth and lost it at another. Now, once #254's bars have dropped the calls on too
few k-mers, each genotype left must hold at least `min_share` of their reads. One that doesn't is
dropped and named, and the shares are recomputed over the rest.
"""

import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
sys.path.insert(0, os.path.join(REPO, "tests"))

import genotypingpipeline as gp  # noqa: E402
import test_mixed_infection  # noqa: E402

Call = gp.Call


def judge(calls, min_share=0.01):
    kept, dropped, unsupported, low_share = gp.judge_calls(calls, min_share, 0.01, 2, 5.0, 0)
    assert unsupported == [], unsupported
    return kept, dropped, low_share


def names(kept):
    return [call[0] for call in kept]


class TheRule(unittest.TestCase):

    def test_just_under_the_minimum_is_dropped_and_exactly_at_it_is_kept(self):
        kept, _, low = judge([Call("G1", 9901, 50, 60), Call("G2", 99, 50, 60)])   # 0.0099
        self.assertEqual(names(kept), ["G1"])
        self.assertEqual(low, [(Call("G2", 99, 50, 60), 0.0099)])
        kept, _, low = judge([Call("G1", 9900, 50, 60), Call("G2", 100, 50, 60)])  # 0.01
        self.assertEqual((names(kept), low), (["G1", "G2"], []))

    def test_the_kept_shares_add_up_to_1_after_a_drop(self):
        kept, _, low = judge([Call("G1", 700, 50, 60), Call("G2", 300, 50, 60), Call("G3", 5, 50, 60)])
        self.assertEqual(kept, [("G1", 0.7, 1000, 50), ("G2", 0.3, 1000, 50)])
        self.assertEqual([call.genotype for call, _ in low], ["G3"])

    def test_calls_on_too_few_kmers_go_first_and_do_not_count_in_the_shares(self):
        # G3's 90,000 reads sit on 1 of its k-mers (#254). Counted, they would put G2 under 1%.
        kept, dropped, low = judge([Call("G1", 950, 50, 60), Call("G2", 50, 50, 60), Call("G3", 90000, 1, 60)])
        self.assertEqual(names(kept), ["G1", "G2"])
        self.assertEqual((dropped, low), ([Call("G3", 90000, 1, 60)], []))

    def test_0_switches_it_off(self):
        kept, _, low = judge([Call("G1", 999999, 50, 60), Call("G2", 1, 50, 60)], min_share=0)
        self.assertEqual((names(kept), low), (["G1", "G2"], []))

    def test_a_minimum_no_genotype_reaches_leaves_the_gene_without_one(self):
        kept, _, low = judge([Call("G1", 60, 50, 60), Call("G2", 40, 50, 60)], min_share=1)
        self.assertEqual((kept, len(low)), ([], 2))


class TheSetting(unittest.TestCase):

    def test_the_default_is_1_percent(self):
        self.assertEqual(gp.RunSettings.__dataclass_fields__["min_share"].default, 0.01)

    def problems(self, min_share):
        settings = gp.RunSettings(batch_dir="out", db_file=__file__, min_reads=10, min_share=min_share, threads=1,
                                  installation_directory=REPO + "/", scratch_dir=None)
        return [p.text for p in gp.check_inputs([("a_1.fastq", "a_2.fastq")], settings)]

    def test_only_0_to_1_is_accepted(self):
        for value in (0, 0.01, 0.5, 1):
            with self.subTest(value=value):
                self.assertEqual(self.problems(value), [])
        for value in (-0.01, 1.01, 2, float("nan"), float("inf")):
            with self.subTest(value=value):
                self.assertEqual(self.problems(value),
                                 ["Minimum genotype share must be between 0 and 1 (0.01 is 1%)"])


class ASample(test_mixed_infection.GenotypedSample):
    """Through genotype_batch, with test_mixed_infection's fake tools: n reads per genotype, and the
    average depth samtools reports."""

    def sample(self, counts, depth=10, **settings):
        self.depth(depth)
        self.lines = []
        self.run_sample(counts, log=lambda *a: self.lines.append(" ".join(map(str, a))), **settings)
        card = self.text("s_1_IDCard.txt").splitlines()
        return card[gp.orderedHyperLoci.index("ul1")]

    def test_the_depth_does_not_change_the_calls(self):
        # G2 has 30% of the reads. At depth 1000 the old rule wanted 20 reads for 0.02 and called neither.
        counts = {("ul1", "G1"): 7, ("ul1", "G2"): 3}
        shallow = self.sample(counts, depth=10)
        self.assertEqual(shallow, "ul1\tG1\t0.7\t10\t1\tG2\t0.3\t10\t1")
        self.assertEqual(self.sample(counts, depth=1000), shallow)

    def test_a_dropped_genotype_is_named_in_the_log_and_the_window(self):
        card = self.sample({("ul1", "G1"): 249, ("ul1", "G2"): 1})
        self.assertEqual(card, "ul1\tG1\t1.0\t249\t1")
        line = "ul1: G2 dropped, share 0.004, below 0.01"
        self.assertIn(line + "\n", self.text("s_1_logFile.txt"))
        self.assertIn(line, self.lines)

    def test_a_share_just_under_the_minimum_is_not_rounded_up_to_it(self):
        self.sample({("ul1", "G1"): 1034, ("ul1", "G2"): 10})   # 0.00958
        self.assertIn("ul1: G2 dropped, share 0.009, below 0.01", self.lines)


if __name__ == "__main__":
    unittest.main()
