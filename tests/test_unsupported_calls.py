"""Genotyping keeps a minor call only where its share is backed by k-mers (#406).

A genotype's **share** counts the reads its k-mers matched; the evidence for it is its **k-mer
coverage**. The two can disagree completely. Two k-mers that happen to sit where the sample is
deeply covered are matched by every read crossing them, so they take a large share of a gene's
reads while almost none of the genotype's own k-mers were found: `rl6` G2 reaches a 0.48 share on
2 of its 29 database k-mers, in a sample whose own consensus carries those two k-mers.

A minor call is **unsupported**, and dropped, when both:

- its **reads per k-mer** is at least `unsupported_ratio` times the gene's main call's, so its reads
  pile onto a couple of k-mers instead of spreading over the genotype as the main call's do; and
- its **k-mer coverage** is at most `unsupported_coverage`.

Both are needed. A genotype with very few k-mers in the database shows a high reads per k-mer
whenever it is genuinely there -- `ul73` G4C has one k-mer, so every read crossing it matches --
and only its coverage says whether the sample was looked at properly.

The rule measures a call against its gene's main call, so it never judges that call, nor a gene's
only call. Those are #409.
"""

import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import batch  # noqa: E402
import genotypingpipeline as gp  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_mixed_infection  # noqa: E402

Call = gp.Call   # genotype, reads (matched), kmers (matched), db_kmers (the genotype's in the database)


def judge(calls, ratio=5.0, coverage=0.10):
    """The gene's calls under the rule alone: no minimum share, and #254's bars set so low that
    only this rule can drop anything."""
    kept, dropped, unsupported, low_share = gp.judge_calls(calls, 0, 0, 1, ratio, coverage)
    assert (dropped, low_share) == ([], []), (dropped, low_share)
    return kept, unsupported


class TheRule(unittest.TestCase):

    def test_a_minor_calls_share_is_not_kept_without_the_kmers_behind_it(self):
        # rl6 in a clinical sample: G2 took 0.48 of the gene's reads from 2 of its 29 k-mers,
        # 12.2 times the reads per k-mer of G6, which found 26 of its 229
        kept, unsupported = judge([Call("G6", 67, 26, 229), Call("G2", 63, 2, 29)])
        self.assertEqual(kept, [("G6", 1.0, 67, 26)])

    def test_a_genotype_with_few_kmers_in_the_database_is_kept_where_it_found_them_all(self):
        # ul73 G4C has one k-mer in the database, so every read crossing it matches and its reads per
        # k-mer is 19.8 times G3B's -- but it found the one k-mer there is, and three samples' own
        # genomes carry it. Coverage, not reads per k-mer, tells it from an unsupported call.
        kept, unsupported = judge([Call("G3B", 17, 24, 117), Call("G4A", 16, 19, 47), Call("G4C", 14, 1, 1)])
        self.assertEqual([call[0] for call in kept], ["G3B", "G4A", "G4C"])
        self.assertEqual(unsupported, [])

    def test_a_thin_minor_is_kept_where_its_reads_spread_over_the_kmers_it_found(self):
        # ul74 G2B is the 5% mixture's real minor (#254's calibration): 5 of 413 k-mers is a coverage of
        # 0.012, under the bar, but 3.4 times the main call's reads per k-mer, under the ratio
        kept, unsupported = judge([Call("G3", 1823, 366, 398), Call("G2B", 84, 5, 413)])
        self.assertEqual([call[0] for call in kept], ["G3", "G2B"])
        self.assertEqual(unsupported, [])

    def test_every_minor_of_a_mixed_sample_is_kept(self):
        # rl13 in a clinical sample with two strains: G10 is coverage 0.027, under the bar, at 2.1 times
        kept, unsupported = judge([Call("G7", 65, 12, 372), Call("G6", 1887, 177, 224),
                                   Call("G8", 562, 287, 451), Call("G10", 264, 12, 452)])
        self.assertEqual(sorted(call[0] for call in kept), ["G10", "G6", "G7", "G8"])
        self.assertEqual(unsupported, [])

    def test_the_main_call_is_the_measure_and_is_never_unsupported(self):
        # the same 2-of-29 call, this time holding most of the gene's reads: nothing measures it
        kept, unsupported = judge([Call("G2", 63, 2, 29), Call("G6", 10, 26, 229)])
        self.assertEqual(sorted(call[0] for call in kept), ["G2", "G6"])
        self.assertEqual(unsupported, [])

    def test_an_unsupported_call_is_reported_with_what_measured_it(self):
        # the sample's log names the call and how far over the main call's reads per k-mer it was
        kept, unsupported = judge([Call("G6", 67, 26, 229), Call("G2", 63, 2, 29)])
        (call, ratio), = unsupported
        self.assertEqual(call, Call("G2", 63, 2, 29))
        self.assertAlmostEqual(ratio, 12.2, places=1)

    def test_a_genes_only_call_is_never_unsupported(self):
        # no main call to measure against: #409
        self.assertEqual(judge([Call("G6", 67, 2, 229)]), ([("G6", 1.0, 67, 2)], []))


class WeakSurvivor(unittest.TestCase):
    """Dropping a call recomputes the gene's shares, so the call left can reach 1.00 and read as a
    confident single genotype while resting on a fraction of its own k-mers. The sample is warned
    when it does (#406), since the ID card holds a call's matched k-mers but not how many there were."""

    def test_a_gene_left_on_a_fraction_of_its_kmers_warns(self):
        # rl6: G6 0.52 / G2 0.48 becomes G6 1.00, on 26 of 229 k-mers
        self.assertEqual(
            gp.weak_survivor_warnings([("rl6", Call("G6", 67, 26, 229))], 0.50),
            ["thin evidence where a genotype was dropped: 1 gene (rl6 G6 on 26 of 229 k-mers)"])

    def test_a_gene_left_on_most_of_its_kmers_does_not_warn(self):
        # rl12 in another sample: G1A 1.00 on 234 of 238 k-mers is not thin
        self.assertEqual(gp.weak_survivor_warnings([("rl12", Call("G1A", 78, 234, 238))], 0.50), [])


def kmer(n):
    """A distinct 17-mer of A and C only, so no two of them are each other's reverse complement."""
    return "".join("AC"[(n >> bit) & 1] for bit in range(17))


# One gene with an unsupported second call, in the shape the clinical samples have it: the main call's
# reads spread over 13 of its 28 k-mers, the other's pile onto 2 of its 22 at 6.0 times the reads per
# k-mer. Dropping it leaves the gene reading 1.00 on 13 of 28 k-mers, a coverage of 0.46.
GENE = "ul1"
DB_KMERS = {"G1": 28, "G2": 22}
MATCHED = {"G1": 13, "G2": 2}
READS = {"G1": 10, "G2": 60}
THINNED_KMERS = {(GENE, g, i): kmer(h * 64 + i) for h, g in enumerate(DB_KMERS) for i in range(DB_KMERS[g])}
THINNED = {(GENE, g, i): READS[g] if i < MATCHED[g] else 0 for g in DB_KMERS for i in range(DB_KMERS[g])}


class AThinnedGene(test_mixed_infection.GenotypedSample):
    """A sample whose gene keeps one call because the other was unsupported (#406). The k-mers a
    genotype has in the database are what the rule weighs, so each genotype here has many, most of them
    in no read -- as a clinical sample's are."""

    kmers = THINNED_KMERS

    def test_the_sample_warns_that_the_call_left_rests_on_a_fraction_of_its_kmers(self):
        result = self.run_sample(THINNED)
        self.assertEqual(
            result.warnings,
            ["thin evidence where a genotype was dropped: 1 gene (ul1 G1 on 13 of 28 k-mers)"])
        self.assertIn("s: thin evidence where a genotype was dropped", self.text(batch.SUMMARY_NAME))

    def test_the_id_card_holds_the_call_left_and_the_log_says_what_went(self):
        self.run_sample(THINNED)
        lines = self.text("s_1_IDCard.txt").splitlines()
        self.assertEqual(lines[gp.orderedHyperLoci.index(GENE)], "ul1\tG1\t1.0\t130\t13")
        self.assertIn("ul1: G2 dropped, unsupported: 6.0 times the gene's main call's reads per k-mer, "
                      "on 2 of 22 k-mers\n", self.text("s_1_logFile.txt"))

    def test_a_gene_whose_calls_all_hold_up_neither_warns_nor_loses_one(self):
        # the same gene with the second call's reads spread over its k-mers instead of piled on two
        spread = {**THINNED, **{(GENE, "G2", i): 4 for i in range(DB_KMERS["G2"])}}
        result = self.run_sample(spread)
        self.assertEqual(result.warnings, [])
        lines = self.text("s_1_IDCard.txt").splitlines()
        self.assertEqual(lines[gp.orderedHyperLoci.index(GENE)].split("\t")[1::4], ["G1", "G2"])


    def test_the_rule_and_the_warning_take_their_numbers_from_the_run_settings(self):
        # a ratio above this gene's 6.0 keeps the call; a warning bar under its 0.46 keeps the warning off
        self.assertEqual(self.run_sample(THINNED, unsupported_ratio=7.0).warnings, [])
        self.assertEqual(self.run_sample(THINNED, unsupported_coverage=0.05).warnings, [])
        self.assertEqual(self.run_sample(THINNED, weak_survivor_coverage=0.40).warnings, [])


class Defaults(unittest.TestCase):

    def test_calibrated_on_the_clinical_run_and_the_smoke_mixtures(self):
        """Among the calls the rule can reach (coverage at or under the bar), genuine minors reach 3.4
        times the main call's reads per k-mer and the artefacts start at 7.8, so 5.0 sits between them
        with about 1.5 times either way. At 5.0 and 0.10 the rule drops 6 calls across 5 of 24 clinical
        samples and no genuine call, and ul73 G4C, at a coverage of 1.00, is untouched. 21 of those 24
        samples have every main call on all of its k-mers, so a warning bar of 0.50 is clear of normal.
        ADR-0014."""
        fields = gp.RunSettings.__dataclass_fields__
        self.assertEqual(fields["unsupported_ratio"].default, 5.0)
        self.assertEqual(fields["unsupported_coverage"].default, 0.10)
        self.assertEqual(fields["weak_survivor_coverage"].default, 0.50)


if __name__ == "__main__":
    unittest.main()
