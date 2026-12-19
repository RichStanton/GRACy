"""Genotyping warns of a sample whose reads reach too little of the reference (#409).

#293's average coverage is over the positions reads reach, so a sample with a quarter of Merlin unsequenced
can still read 58-fold and pass. Its genes there get no call, or a lone call on a few k-mers that nothing
judges. The **breadth** (the share of Merlin at least one read covers, as reads filtering reports it)
separates such samples: 60-78% in a 24-sample clinical run, against 94-99% for the rest. Under 85% warns.
"""

import math
import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
sys.path.insert(0, os.path.join(REPO, "tests"))

import genotypingpipeline as gp  # noqa: E402
import test_low_coverage  # noqa: E402
import test_mixed_infection  # noqa: E402
import toolrunner  # noqa: E402

MERLIN = 235646
GENES = gp.orderedHyperLoci


class ASampleWithPartOfMerlinUnsequenced(test_mixed_infection.GenotypedSample):
    """All 13 genes, every one called; samtools depth reports `covered` positions of Merlin, each at
    `depth` reads. #293's bars are on, at their defaults."""

    kmers = test_low_coverage.kmers()
    low_coverage, no_call_min_genes = 40, 3
    min_breadth = gp.RunSettings.__dataclass_fields__["min_breadth"].default

    def reach(self, covered, depth=127):
        self.inst.tool(toolrunner.TOOLS["samtools"][0], "samtools",
                       "seq 1 %d | awk '{print \"ref\\t\"$1\"\\t%d\"}'" % (covered, depth))
        return self.run_sample({(gene, "G1"): 10 for gene in GENES}).warnings

    def test_a_high_average_with_75_percent_of_merlin_reached_warns(self):
        self.assertEqual(self.reach(math.ceil(MERLIN * 0.75)),
                         ["low breadth: reads cover 75% of Merlin (a fully sequenced sample: over 90%); "
                          "genes in the rest could have no call, or a call on few k-mers"])

    def test_reaching_85_percent_does_not_warn_and_just_under_is_not_shown_as_85(self):
        # 85% of Merlin is not a whole number of positions: the least that reaches it is 85.0004%.
        self.assertEqual(self.reach(math.ceil(MERLIN * 0.85)), [])
        [warning] = self.reach(math.ceil(MERLIN * 0.85) - 1)   # 84.9998%
        self.assertTrue(warning.startswith("low breadth: reads cover 84% of Merlin"), warning)

    def test_it_comes_with_the_thin_sample_warnings_and_goes_where_they_go(self):
        """Like S1 of the clinical run: low coverage, low breadth and genes with no call, all three."""
        lines = []
        self.inst.tool(toolrunner.TOOLS["samtools"][0], "samtools",
                       "seq 1 %d | awk '{print \"ref\\t\"$1\"\\t34\"}'" % math.ceil(MERLIN * 0.60))
        result = self.run_sample({(gene, "G1"): 10 for gene in GENES if gene not in ("rl6", "rl12", "ul73")},
                                 log=lambda *a: lines.append(" ".join(map(str, a))))
        low, breadth, no_call = result.warnings
        self.assertTrue(low.startswith("low coverage (34.0-fold"), low)
        self.assertTrue(breadth.startswith("low breadth: reads cover 60% of Merlin"), breadth)
        self.assertEqual(no_call, "no call in 3 of 13 genes (rl6, rl12, ul73)")
        self.assertIn("s: %s; %s; %s" % (low, breadth, no_call), self.text("batch_summary.txt"))
        self.assertIn("WARNING: %s\n" % breadth, self.text("s_1_logFile.txt"))
        self.assertIn("Warning: %s\n" % breadth, lines)

    def test_the_log_says_what_the_average_is_over_and_gives_the_breadth(self):
        self.reach(math.ceil(MERLIN * 0.749), depth=58)
        log = self.text("s_1_logFile.txt")
        self.assertIn("Average coverage, over the reference positions reads reach: 58.0\n", log)
        self.assertIn("Breadth (Merlin covered by at least one read): 74.9%\n", log)

    def test_each_genotype_s_log_line_gives_its_kmers_and_kmer_coverage(self):
        """So a share of 1.00 on 3 of 132 k-mers can be seen: the ID card holds the k-mers matched, not
        how many the genotype has (its format is left alone: genotypeplot.py and users read it)."""
        self.reach(MERLIN)
        log = self.text("s_1_logFile.txt")
        self.assertIn("ul9\tFor genotype G1 there are 10 reads matching, on 1 of 1 k-mers (k-mer coverage 1.000)\n", log)
        self.assertIn("ul9\tFor genotype G2 there are 0 reads matching, on 0 of 1 k-mers (k-mer coverage 0.000)\n", log)


if __name__ == "__main__":
    unittest.main()
