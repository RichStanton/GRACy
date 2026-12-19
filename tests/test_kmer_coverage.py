"""Genotyping keeps a call only on enough of its genotype's k-mers (#254).

A genotype was called in a gene when enough reads held its k-mers. Nothing required more than one
k-mer, so one stray or shared k-mer could call a genotype the sample doesn't carry: since #249,
merlinVar's ul73 is G3B on 1 of G3B's 118 k-mers. A call is now kept only when:

- its **k-mer coverage**, the fraction of the genotype's own database k-mers found (each counted in
  more than `min_reads` reads), is at least `min_kmer_coverage`; and
- it has at least `min_kmers` matched k-mers (2), or all of them for a genotype that has fewer.

A dropped call is left off the ID card, the kept calls' shares are recomputed over the kept reads,
and the sample's log names it. The calls left must then each reach the minimum share (#292,
test_min_share.py).
"""

import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import genotypingpipeline as gp  # noqa: E402

Call = gp.Call   # genotype, reads (matched), kmers (matched), db_kmers (the genotype's in the database)


def judge(calls, coverage=0.05, floor=2):
    kept, dropped, unsupported, low_share = gp.judge_calls(calls, 0, coverage, floor, 5.0, 0)   # no minimum share
    assert unsupported == [], unsupported
    assert low_share == []
    return kept, dropped


class KeptCalls(unittest.TestCase):

    def test_a_low_coverage_call_is_dropped_and_the_shares_recomputed(self):
        # merlinVar's ul73 before #254, plus a well-covered call beside it
        kept, dropped = judge([Call("G4D", 300, 10, 12), Call("G3B", 100, 3, 118)])
        self.assertEqual(kept, [("G4D", 1.0, 300, 10)])
        self.assertEqual(dropped, [Call("G3B", 100, 3, 118)])

    def test_one_kmer_is_dropped_even_where_it_clears_the_coverage_bar(self):
        # rl5a G1 has 5 k-mers: one of them is 20% coverage, over a 5% bar, but a lone k-mer
        kept, dropped = judge([Call("G1", 50, 1, 5), Call("G6", 400, 70, 74)])
        self.assertEqual(kept, [("G6", 1.0, 400, 70)])
        self.assertEqual(dropped, [Call("G1", 50, 1, 5)])
        kept, dropped = judge([Call("G1", 50, 2, 5)])   # a second k-mer: kept
        self.assertEqual((kept, dropped), ([("G1", 1.0, 50, 2)], []))

    def test_a_genotype_with_fewer_kmers_than_the_floor_is_kept_on_all_of_them(self):
        # ul73 G4C has a single k-mer in the shipped database: found, it is all the evidence there is
        self.assertEqual(judge([Call("G4C", 80, 1, 1)]), ([("G4C", 1.0, 80, 1)], []))
        self.assertEqual(judge([Call("G4C", 80, 1, 1)], floor=3), ([("G4C", 1.0, 80, 1)], []))

    def test_a_gene_whose_calls_are_all_dropped_has_no_call(self):
        # merlinVar's ul73 since #249: G3B on 1 of 118 k-mers was its only call
        self.assertEqual(judge([Call("G3B", 78, 1, 118)]), ([], [Call("G3B", 78, 1, 118)]))

    def test_a_genotype_with_no_reads_is_no_call_and_not_reported_as_dropped(self):
        kept, dropped = judge([Call("G2", 0, 0, 50), Call("G3", 40, 30, 60)])
        self.assertEqual((kept, dropped), ([("G3", 1.0, 40, 30)], []))

    def test_the_bars_are_inclusive(self):
        # 5 of 100 k-mers is exactly a 5% bar; 2 k-mers exactly the floor
        self.assertEqual(judge([Call("G1", 20, 5, 100)])[0], [("G1", 1.0, 20, 5)])
        self.assertEqual(judge([Call("G1", 20, 2, 10)], coverage=0.2)[0], [("G1", 1.0, 20, 2)])
        # 0.07 * 100 is 7.000000000000001 in floating point: 7 of 100 k-mers still meets a 7% bar
        self.assertEqual(judge([Call("G1", 20, 7, 100)], coverage=0.07)[0], [("G1", 1.0, 20, 7)])


class Defaults(unittest.TestCase):

    def test_set_low_so_low_proportion_variants_still_show(self):
        """Calibrated (#254) on merlin, merlinVar, smoke mixtures with PAV11 at 30%, 10% and 5%, and two
        clinical samples: 0.01 keeps every real PAV11 minor (the lowest, 5%'s ul74 G2B, at 0.017) and
        every mixed verdict; 0.02 already drops that minor. The floor of 2 drops one-k-mer calls."""
        fields = gp.RunSettings.__dataclass_fields__
        self.assertEqual(fields["min_kmer_coverage"].default, 0.01)
        self.assertEqual(fields["min_kmers"].default, 2)


if __name__ == "__main__":
    unittest.main()
