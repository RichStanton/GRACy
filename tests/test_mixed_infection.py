"""Genotyping flags a likely mixed infection from the sample's ID card (#237).

A sample with more than one HCMV strain is assembled into one consensus, which can be a blend that
matches neither. Genotyping's ID card already lists, per gene, every genotype found, with its share of
the gene's matched reads. A sample is **likely mixed** when at
least `min_genes` (2) genes each have a second genotype with a share of at least `min_share` (0.10):
any two genes, since a mixture needn't show in the same genes. A warning only: the ID card, the
assembly and every other output are unchanged.

ID card line: gene, then per called genotype: genotype, share, the gene's total matched reads, the
genotype's matched k-mers (tab-separated). A gene with no call is its name alone.
"""

import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import batch  # noqa: E402
import genotypingpipeline as gp  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_toolrunner import FakeInstall, toolrunner  # noqa: E402


def card(*genes):
    """An ID card: each gene is (name, [(genotype, share), ...])."""
    lines = []
    for name, calls in genes:
        lines.append(name + "".join("\t%s\t%s\t1000\t50" % (g, share) for g, share in calls))
    return "\n".join(lines) + "\n"


ONE_STRAIN = card(*[(g, [("G1", 1.0)]) for g in gp.orderedHyperLoci])


class LikelyMixed(unittest.TestCase):

    def test_one_strain_everywhere_is_not_flagged(self):
        mixed = gp.likely_mixed(ONE_STRAIN)
        self.assertFalse(mixed.flag)
        self.assertEqual(mixed.genes, [])

    def with_genes(self, changed):
        """ONE_STRAIN with some genes' calls replaced."""
        return card(*[(g, changed.get(g, [("G1", 1.0)])) for g in gp.orderedHyperLoci])

    def test_two_genotypes_in_three_genes_is_flagged_and_all_listed(self):
        mixed = gp.likely_mixed(self.with_genes({
            "ul73": [("G1", 0.62), ("G4B", 0.38)],
            "rl13": [("G2", 0.3), ("G5", 0.7)],
            "ul146": [("G7", 0.55), ("G1", 0.45)]}))
        self.assertTrue(mixed.flag)
        self.assertEqual(mixed.genes, [("rl13", [("G5", 0.7), ("G2", 0.3)]),
                                       ("ul73", [("G1", 0.62), ("G4B", 0.38)]),
                                       ("ul146", [("G7", 0.55), ("G1", 0.45)])])
        self.assertEqual(mixed.qualifying, mixed.genes)

    def test_one_stray_second_genotype_is_not_flagged_but_is_listed(self):
        mixed = gp.likely_mixed(self.with_genes({"ul139": [("G1", 0.6), ("G2", 0.4)]}))
        self.assertFalse(mixed.flag)
        self.assertEqual(mixed.genes, [("ul139", [("G1", 0.6), ("G2", 0.4)])])

    def test_low_second_genotypes_in_many_genes_are_not_flagged(self):
        changed = {g: [("G1", 0.95), ("G2", 0.05)] for g in gp.orderedHyperLoci}
        mixed = gp.likely_mixed(self.with_genes(changed))
        self.assertFalse(mixed.flag)
        self.assertEqual(len(mixed.genes), 13)
        self.assertEqual(mixed.qualifying, [])

    def test_a_gene_with_no_call(self):
        text = self.with_genes({"rl5a": [("G1", 0.5), ("G2", 0.5)], "ul1": [("G3", 0.5), ("G4", 0.5)]})
        text = text.replace("ul73\tG1\t1.0\t1000\t50\n", "ul73\n")
        self.assertIn("ul73\n", text)
        self.assertTrue(gp.likely_mixed(text).flag)

    def test_exactly_two_genes_at_exactly_the_minimum_share_is_flagged(self):
        mixed = gp.likely_mixed(self.with_genes({"rl5a": [("G1", 0.9), ("G2", 0.1)],
                                                 "ul1": [("G3", 0.9), ("G4", 0.1)]}))
        self.assertTrue(mixed.flag)

    def test_just_under_either_edge_is_not_flagged(self):
        self.assertFalse(gp.likely_mixed(self.with_genes({"rl5a": [("G1", 0.9), ("G2", 0.1)],
                                                          "ul1": [("G3", 0.91), ("G4", 0.09)]})).flag)
        self.assertFalse(gp.likely_mixed(self.with_genes({"rl5a": [("G1", 0.5), ("G2", 0.5)]})).flag)

    def test_the_rule_takes_its_numbers(self):
        text = self.with_genes({"rl5a": [("G1", 0.8), ("G2", 0.2)], "ul1": [("G3", 0.8), ("G4", 0.2)]})
        self.assertFalse(gp.likely_mixed(text, min_genes=3).flag)
        self.assertFalse(gp.likely_mixed(text, min_share=0.25).flag)
        self.assertTrue(gp.likely_mixed(text, min_genes=2, min_share=0.2).flag)

    def test_a_real_cards_shares_as_genotyping_writes_them(self):
        # str() of a share, as _genotype_sample writes it, and three genotypes in one gene.
        text = "rl5a\tG1\t0.6666666666666666\t3\t5\tG2\t0.3333333333333333\t3\t4\n" \
               "ul1\tG3\t0.5\t4\t2\tG4\t0.25\t4\t2\tG5\t0.25\t4\t1\n"
        mixed = gp.likely_mixed(text)
        self.assertTrue(mixed.flag)
        self.assertEqual(mixed.genes[1], ("ul1", [("G3", 0.5), ("G4", 0.25), ("G5", 0.25)]))


# Four 17-mers, one per genotype of two genes, none the reverse complement of another.
KMERS = {("ul1", "G1"): "AAACCCGGGTTTACGTA", ("ul1", "G2"): "AAAGGGCCCTTTAGCTA",
         ("ul9", "G1"): "ACACACGTGTGTCATGA", ("ul9", "G2"): "AGAGAGCTCTCTGATCA"}


class GenotypedSample(unittest.TestCase):
    """A sample through genotype_batch with fake tools: fastuniq writes reads holding the database's
    k-mers, `n` reads per genotype; jellyfish reports every k-mer as frequent; samtools gives an
    average depth, which plays no part in the calls (#292). The database holds only some of the 13 genes, so
    the warnings for low coverage and genes with no call are off (#293; test_low_coverage.py), and samtools
    reports one position, so the low breadth warning is off too (#409; test_genotyping_breadth.py)."""

    kmers = KMERS
    low_coverage, no_call_min_genes = 0, 14
    min_breadth = 0

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="mixed237_")
        self.addCleanup(shutil.rmtree, self.dir)
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        self.addCleanup(os.environ.__setitem__, "PATH", os.environ.get("PATH", ""))
        self.inst = FakeInstall()
        self.addCleanup(self.inst.cleanup)
        env = lambda tool: toolrunner.TOOLS[tool][0]  # noqa: E731
        self.inst.tool(env("bowtie2"), "bowtie2", ":")
        self.depth(10)
        self.db = os.path.join(self.dir, "db.txt")
        with open(self.db, "w") as fh:
            fh.write("gene\tgenotype\tkmers\n")
            grouped = {}
            for key, kmer in self.kmers.items():
                # The database holds a genotype's k-mers comma-separated in one row; a key longer than
                # (gene, genotype) is another k-mer for that genotype (#406).
                grouped.setdefault((key[0], key[1]), []).append(kmer)
            for (gene, genotype), kmers in grouped.items():
                fh.write("%s\t%s\t%s\n" % (gene, genotype, ",".join(kmers)))
        self.reads = os.path.join(self.dir, "reads")
        self.out = os.path.join(self.dir, "out")
        self.scratch = os.path.join(self.dir, "scratch")
        for d in (self.reads, self.scratch):
            os.mkdir(d)

    def depth(self, depth):
        self.inst.tool(toolrunner.TOOLS["samtools"][0], "samtools", 'echo "ref\t1\t%d"' % depth)

    def run_sample(self, counts, log=lambda *a: None, names=("s_1.fastq", "s_2.fastq"), **settings):
        """counts: (gene, genotype) -> reads holding its k-mer. names: the read files'."""
        reads = []
        for key, n in counts.items():
            for i in range(n):
                seq = "T" * 5 + self.kmers[key] + "T" * 5
                name = "_".join(str(part) for part in key)   # the whole key, so k-mers differ (#406)
                reads.append("@%s_%d\n%s\n+\n%s\n" % (name, i, seq, "I" * len(seq)))
        dedup = os.path.join(self.dir, "dedup.fq")
        with open(dedup, "w") as fh:
            fh.write("".join(reads))
        self.inst.tool(toolrunner.TOOLS["fastuniq"][0], "fastuniq", 'cp %s "$6"; : > "$8"' % dedup)
        # jellyfish query: 100 for a k-mer the reads hold, 0 for one they don't, as the real one counts.
        present = " ".join(self.kmers[key] for key, n in counts.items() if n)
        self.inst.tool(toolrunner.TOOLS["jellyfish"][0], "jellyfish",
                       'if [ "$1" = query ]; then shift 2; for k in "$@"; do\n'
                       '  case " %s " in *" $k "*) echo "$k 100";; *) echo "$k 0";; esac; done; fi' % present)
        pair = []
        for n, name in enumerate(names, 1):
            pair.append(os.path.join(self.reads, name))
            with open(pair[-1], "w") as fh:
                fh.write("@r/%d\nACGT\n+\nIIII\n" % n)
        values = dict(batch_dir=self.out, db_file=self.db, min_reads=10, min_share=0.01, threads=1,
                      installation_directory=self.inst.dir, scratch_dir=self.scratch,
                      low_coverage=self.low_coverage, no_call_min_genes=self.no_call_min_genes,
                      min_breadth=self.min_breadth)
        values.update(settings)
        [result] = gp.genotype_batch([tuple(pair)], gp.RunSettings(**values), log=log)
        self.assertTrue(result.ok, result.reason)
        return result

    def text(self, name):
        with open(os.path.join(self.out, name)) as fh:
            return fh.read()


class AGenotypedSample(GenotypedSample):

    # A k-mer with no reads is jellyfish's 0 (no read to look up); KMERS order is the database's.
    MIXED = {("ul1", "G1"): 7, ("ul1", "G2"): 3, ("ul9", "G1"): 6, ("ul9", "G2"): 4}
    PHRASE = "likely mixed infection: 2 genes with 2+ genotypes (ul1 G1 0.70/G2 0.30, ul9 G1 0.60/G2 0.40)"

    def test_a_mixed_sample_completes_with_the_warning(self):
        result = self.run_sample(self.MIXED)
        self.assertEqual(result.warnings, [self.PHRASE])
        summary = self.text(batch.SUMMARY_NAME)
        self.assertIn("Completed with warnings:", summary)
        self.assertIn("s: " + self.PHRASE, summary)

    def test_the_log_lists_every_gene_with_two_or_more_genotypes(self):
        self.run_sample(self.MIXED)
        log = self.text("s_1_logFile.txt")
        self.assertIn("Genes with 2+ genotypes (likely mixed infection: at least 2 genes with a second "
                      "genotype at 0.10 or more):\n  ul1: G1 0.70, G2 0.30\n  ul9: G1 0.60, G2 0.40\n", log)

    def test_the_id_card_is_unchanged(self):
        self.run_sample(self.MIXED)
        lines = self.text("s_1_IDCard.txt").splitlines()
        self.assertEqual(lines[gp.orderedHyperLoci.index("ul1")], "ul1\tG1\t0.7\t10\t1\tG2\t0.3\t10\t1")
        self.assertEqual(lines[gp.orderedHyperLoci.index("ul9")], "ul9\tG1\t0.6\t10\t1\tG2\t0.4\t10\t1")
        self.assertEqual([l.split("\t")[0] for l in lines], gp.orderedHyperLoci)

    def test_one_stray_gene_is_logged_but_not_a_warning(self):
        result = self.run_sample({("ul1", "G1"): 7, ("ul1", "G2"): 3, ("ul9", "G1"): 10})
        self.assertEqual(result.warnings, [])
        self.assertIn("Genes with 2+ genotypes (not a likely mixed infection: at least 2 genes with a second "
                      "genotype at 0.10 or more):\n  ul1: G1 0.70, G2 0.30\n", self.text("s_1_logFile.txt"))

    def test_a_single_strain_adds_nothing_to_the_log(self):
        # So the smoke golden's logs (merlin, merlinVar: one genotype everywhere) stay byte-identical.
        result = self.run_sample({("ul1", "G1"): 10, ("ul9", "G2"): 10})
        self.assertEqual(result.warnings, [])
        self.assertNotIn("2+ genotypes", self.text("s_1_logFile.txt"))

    def test_the_rule_comes_from_the_run_settings(self):
        self.assertEqual((gp.RunSettings.__dataclass_fields__["mixed_min_genes"].default,
                          gp.RunSettings.__dataclass_fields__["mixed_min_share"].default), (2, 0.10))
        result = self.run_sample(self.MIXED, mixed_min_genes=3)
        self.assertEqual(result.warnings, [])
        result = self.run_sample(self.MIXED, mixed_min_share=0.35)
        self.assertEqual(result.warnings, [])


if __name__ == "__main__":
    unittest.main()
