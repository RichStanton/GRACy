"""Genotyping warns of a sample too thin to trust (#293).

A sample with little coverage ended as "completed" with nothing to say so, even with an empty ID card. On
thinned samples a second strain goes unseen before any gene loses its call: a 20% strain is still flagged at
40-fold and missed at 25, where all 13 genes have a call. So there are two warnings: an average coverage
below 40, and 3 or more genes with no call, which also catches a patchy sample whose average is high.
The average coverage is also written to the sample's log; it was only in the window.
"""

import itertools
import os
import random
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
sys.path.insert(0, os.path.join(REPO, "tests"))

import batch  # noqa: E402
import genotypingpipeline as gp  # noqa: E402
import test_mixed_infection  # noqa: E402
import toolrunner  # noqa: E402

GENES = gp.orderedHyperLoci
LOW = "low coverage (%s-fold, below 40): genotypes, or a second strain, could be missed"


def kmers():
    """A k-mer for two genotypes of each of the 13 genes."""
    rng = random.Random(293)
    return {(gene, genotype): "".join(rng.choice("ACGT") for _ in range(17))
            for gene in GENES for genotype in ("G1", "G2")}


class AThinSample(test_mixed_infection.GenotypedSample):
    """Through genotype_batch with fake tools: which genes have reads, and the depth samtools reports."""

    kmers = kmers()
    low_coverage = gp.RunSettings.__dataclass_fields__["low_coverage"].default
    no_call_min_genes = gp.RunSettings.__dataclass_fields__["no_call_min_genes"].default

    def warnings(self, depth, missing=(), second=(), **settings):
        self.lines = []
        self.depth(depth)
        counts = {(gene, "G1"): 10 for gene in GENES if gene not in missing}
        counts.update({(gene, "G2"): 4 for gene in second})
        return self.run_sample(counts, log=lambda *a: self.lines.append(" ".join(map(str, a))), **settings).warnings

    def test_a_good_sample_has_no_warning(self):
        self.assertEqual(self.warnings(127), [])

    def test_below_40_warns_and_exactly_40_does_not(self):
        self.assertEqual(self.warnings(39), [LOW % "39.0"])
        self.assertEqual(self.warnings(40), [])

    def test_just_under_40_is_not_shown_as_40(self):
        self.inst.tool(toolrunner.TOOLS["samtools"][0], "samtools",
                       "for i in $(seq 1 99); do echo 'ref\t'$i'\t40'; done; echo 'ref\t100\t38'")   # 39.98
        result = self.run_sample({(gene, "G1"): 10 for gene in GENES})
        self.assertEqual(result.warnings, [LOW % "39.9"])

    def test_3_genes_with_no_call_warn_and_2_do_not(self):
        self.assertEqual(self.warnings(300, missing=("ul73", "ul9")), [])
        self.assertEqual(self.warnings(300, missing=("ul73", "ul9", "ul11")),
                         ["no call in 3 of 13 genes (ul9, ul11, ul73)"])   # in the ID card's order

    def test_a_gene_whose_calls_were_all_dropped_has_no_call(self):
        # G1 and G2 at 0.71 and 0.29 of the reads: neither reaches a minimum share of 0.9 (#292)
        self.assertEqual(self.warnings(300, second=("ul1", "ul9", "ul20"), min_share=0.9),
                         ["no call in 3 of 13 genes (ul1, ul9, ul20)"])

    def test_every_warning_a_sample_has_is_given(self):
        low, no_call, mixed = self.warnings(12, missing=("rl6", "ul73", "ul146"), second=("ul1", "ul9"))
        self.assertEqual((low, no_call), (LOW % "12.0", "no call in 3 of 13 genes (rl6, ul73, ul146)"))
        self.assertTrue(mixed.startswith("likely mixed infection: 2 genes"))
        self.assertIn("s: %s; %s; %s" % (low, no_call, mixed), self.text(batch.SUMMARY_NAME))
        for warning in (low, no_call):
            self.assertIn("WARNING: %s\n" % warning, self.text("s_1_logFile.txt"))
            self.assertIn("Warning: %s\n" % warning, self.lines)

    def test_the_average_coverage_is_in_the_log(self):
        self.warnings(127)
        # Says what it averages over since #409: the positions reads reach (test_genotyping_breadth.py).
        self.assertIn("Average coverage, over the reference positions reads reach: 127.0\n", self.text("s_1_logFile.txt"))

    def test_the_bars_are_run_settings(self):
        self.assertEqual((self.low_coverage, self.no_call_min_genes), (40, 3))
        self.assertEqual(self.warnings(39, missing=("ul1", "ul9", "ul20"), low_coverage=30, no_call_min_genes=4), [])


@unittest.skipUnless(os.path.exists(os.path.join(REPO, "src", "condaCurrent", "bin", "jellyfish"))
                     and os.path.isdir(os.path.join(REPO, "testDataset", "reads")), "needs the tools and testDataset")
class MerlinThinned(unittest.TestCase):

    def test_5000_pairs_of_merlin_get_both_warnings(self):
        """6-fold, with 2 genes called. All 100,000 pairs get none: the genotyping smoke run checks that."""
        folder = tempfile.mkdtemp(prefix="thin293_")
        self.addCleanup(shutil.rmtree, folder)
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        self.addCleanup(os.environ.__setitem__, "PATH", os.environ.get("PATH", ""))
        pair = []
        for mate in (1, 2):
            pair.append(os.path.join(folder, "thin_%d.fastq" % mate))
            with open(os.path.join(REPO, "testDataset", "reads", "merlin_%d.fastq" % mate)) as src, \
                    open(pair[-1], "w") as out:
                out.writelines(itertools.islice(src, 4 * 5000))
        scratch = os.path.join(folder, "scratch")
        os.mkdir(scratch)
        settings = gp.RunSettings(
            batch_dir=os.path.join(folder, "out"), min_reads=10, threads=2, scratch_dir=scratch,
            db_file=os.path.join(REPO, "src/scripts/genotyping/kmerDB/mainDB_seqs_filtered.txt"),
            installation_directory=REPO + "/")
        [result] = gp.genotype_batch([tuple(pair)], settings, log=lambda *a: None)
        self.assertTrue(result.ok, result.reason)
        low, no_call = result.warnings
        self.assertRegex(low, r"^low coverage \(6\.\d-fold, below 40\)")
        self.assertRegex(no_call, r"^no call in 11 of 13 genes \(")


if __name__ == "__main__":
    unittest.main()
