"""SNP calling says when too few reads cover the reference to find SNPs (#338).

lofreq reports no SNP where fewer than 10 **usable reads** cover a base (its default filter, --cov-min 10):
reads in a proper pair, not duplicates, with the base at the quality cutoff or above. Nothing said so, so an
empty or short SNP table looked like a real answer. Now the sample's log gives the usable depth, its
low-coverage stretches and the genes in them, and the sample completes with a warning when more than 5% of
the reference is under 10, or when no read matches it at all.
"""

import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import genemodels  # noqa: E402
import toolrunner  # noqa: E402
import usabledepth  # noqa: E402


def depths(*runs):
    """(reads, bases) runs as one depth per base."""
    return [reads for reads, bases in runs for _ in range(bases)]


def report(profile, genes=(), record="ref", reference="ref.fasta"):
    return usabledepth.report({record: profile}, list(genes), reference)


class TheShareUnder10(unittest.TestCase):

    def test_a_well_covered_reference_has_no_warning_and_its_median_in_the_log(self):
        found = report(depths((40, 900), (60, 100)))
        self.assertEqual(found.warnings, [])
        self.assertIn("median 40 usable reads per base", "\n".join(found.log))
        self.assertIn("0% of the reference (0 bases) has fewer than 10", "\n".join(found.log))

    def test_5_percent_under_10_is_no_warning_and_more_is(self):
        self.assertEqual(report(depths((40, 950), (9, 50))).warnings, [])
        self.assertEqual(report(depths((40, 949), (9, 51))).warnings,
                         ["low coverage: 5.1% of the reference has fewer than 10 usable reads, where no SNP can be found"])

    def test_10_reads_are_enough(self):
        self.assertEqual(report(depths((40, 900), (10, 100))).warnings, [])

    def test_the_share_is_rounded_to_a_whole_percent_from_10(self):
        self.assertEqual(report(depths((40, 63), (2, 37))).warnings,
                         ["low coverage: 37% of the reference has fewer than 10 usable reads, where no SNP can be found"])


def stretches(found):
    return [line for line in found.log if line.startswith("low-coverage stretch")]


class Stretches(unittest.TestCase):

    def test_each_stretch_with_its_place_and_length_1_based(self):
        found = report(depths((40, 100), (9, 5), (10, 5), (40, 100), (0, 3), (40, 100)))
        self.assertEqual(stretches(found), ["low-coverage stretch ref:101-105, 5 bases",
                                            "low-coverage stretch ref:211-213, 3 bases"])

    def test_a_stretch_at_each_end_is_listed(self):
        # Unlike assembly's (#297), they aren't left out: no SNP can be found there either.
        found = report(depths((2, 30), (40, 500), (5, 1)))
        self.assertEqual(stretches(found), ["low-coverage stretch ref:1-30, 30 bases",
                                            "low-coverage stretch ref:531-531, 1 base"])

    def test_none(self):
        self.assertEqual(stretches(report([10] * 500)), [])

    def test_each_record_on_its_own(self):
        found = usabledepth.report({"a": depths((40, 10), (3, 2)), "b": depths((3, 2), (40, 10))}, [], "ref.fasta")
        self.assertEqual(stretches(found), ["low-coverage stretch a:11-12, 2 bases",
                                            "low-coverage stretch b:1-2, 2 bases"])


GFF = """##gff-version 3
ref\tGRACy\tgene\t11\t40\t.\t+\t.\tID=A_gene;Name=A
ref\tGRACy\tmRNA\t11\t40\t.\t+\t.\tID=A_mRNA;Parent=A_gene;Name=A.1
ref\texonerate\tCDS\t11\t20\t.\t+\t.\tID=A_cds1;Parent=A_mRNA;Name=A.1
ref\texonerate\tCDS\t31\t40\t.\t+\t.\tID=A_cds2;Parent=A_mRNA;Name=A.1
ref\tGRACy\tgene\t41\t60\t.\t-\t.\tID=B_gene;Name=B
ref\tGRACy\tmRNA\t41\t60\t.\t-\t.\tID=B_mRNA;Parent=B_gene;Name=B.1
ref\texonerate\tCDS\t41\t60\t.\t-\t.\tID=B_cds1;Parent=B_mRNA;Name=B.1
ref\tGRACy\tgene\t71\t80\t.\t+\t.\tID=C_gene;Name=C
ref\tGRACy\tmRNA\t71\t80\t.\t+\t.\tID=C_mRNA;Parent=C_gene;Name=C.1
ref\texonerate\tCDS\t71\t80\t.\t+\t.\tID=C_cds1;Parent=C_mRNA;Name=C.1
"""


def genes():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "ref.gff")
        with open(path, "w") as fh:
            fh.write(GFF)
        return genemodels.read_genes(path)


def gene_lines(found):
    return [line for line in found.log if "bases under 10 usable reads" in line]


class Genes(unittest.TestCase):

    def test_each_gene_with_bases_in_a_stretch_and_how_many(self):
        # 21-30 is A's intron: its bases there don't count. B (minus strand) has 5 of 20; C none.
        found = report(depths((40, 15), (3, 20), (40, 20), (4, 5), (40, 40)), genes())
        self.assertEqual(gene_lines(found), ["A: 10 of 20 bases under 10 usable reads",
                                             "B: 5 of 20 bases under 10 usable reads"])

    def test_none_when_nothing_is_thin(self):
        self.assertEqual(gene_lines(report([40] * 100, genes())), [])

    def test_a_gene_on_a_record_the_reads_werent_counted_on_is_skipped(self):
        found = usabledepth.report({"ref": [3] * 100, "other": [40] * 10}, genes(), "ref.fasta")
        self.assertEqual(len(gene_lines(found)), 3)
        found = usabledepth.report({"other": [40] * 10, "third": [3] * 100}, genes(), "ref.fasta")
        self.assertEqual(gene_lines(found), [])

    def test_a_reference_of_one_record_needs_no_matching_name(self):
        # as genemodels does for the effects (#330)
        found = usabledepth.report({"merlinGenome": [3] * 100}, genes(), "ref.fasta")
        self.assertEqual(len(gene_lines(found)), 3)


class NoReads(unittest.TestCase):

    def test_no_read_at_any_base_warns_once_by_the_references_name(self):
        found = report([0] * 1000, reference="merlin_genome.fasta")
        self.assertEqual(found.warnings, ["no reads match the reference (merlin_genome.fasta)"])

    def test_one_read_somewhere_is_low_coverage_instead(self):
        found = report(depths((0, 999), (1, 1)))
        self.assertEqual([w.split(":")[0] for w in found.warnings], ["low coverage"])


SAMTOOLS = os.path.join(REPO, "src", toolrunner.TOOLS["samtools"][0], "bin", "samtools")


def _read(name, flag, start, qual="IIIII"):   # I: quality 40; #: 2
    mate = 11 if start == 1 else 1
    return "%s\t%d\tref\t%d\t60\t5M\t=\t%d\t15\tACGTA\t%s\n" % (name, flag, start, mate, qual)


HEADER = "@HD\tVN:1.6\tSO:coordinate\n@SQ\tSN:ref\tLN:20\n@SQ\tSN:other\tLN:3\n"
SAM = HEADER + "".join([
    _read("proper", 99, 1), _read("proper", 147, 11),
    _read("lowq", 99, 1, "I#III"), _read("lowq", 147, 11),       # its second base is under 30
    _read("improper", 65, 1), _read("improper", 129, 11),        # aligned, not a proper pair
    _read("duplicate", 1123, 1), _read("duplicate", 1171, 11),   # marked by picard
    _read("secondary", 355, 1),
])


@unittest.skipUnless(os.path.exists(SAMTOOLS), "samtools not installed (%s)" % SAMTOOLS)
class Counting(unittest.TestCase):
    """The count from the BAM lofreq calls from, with the real samtools."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runner = toolrunner.ToolRunner(REPO + "/")

    def bam(self, sam):
        path = os.path.join(self.tmp.name, "in.sam")
        with open(path, "w") as fh:
            fh.write(sam)
        self.runner.run("samtools", "sort", "-o", path[:-3] + "bam", path)
        return path[:-3] + "bam"

    def test_proper_pairs_no_duplicates_bases_at_the_cutoff(self):
        depths = usabledepth.count(self.runner, self.bam(SAM), 30, os.path.join(self.tmp.name, "depth.txt"))
        self.assertEqual(depths, {"ref": [2, 1, 2, 2, 2] + [0] * 5 + [2] * 5 + [0] * 5, "other": [0, 0, 0]})

    def test_the_cutoff_is_the_runs(self):
        depths = usabledepth.count(self.runner, self.bam(SAM), 2, os.path.join(self.tmp.name, "depth.txt"))
        self.assertEqual(depths["ref"][:5], [2] * 5)

    def test_a_bam_with_no_reads_counts_every_base(self):
        depths = usabledepth.count(self.runner, self.bam(HEADER), 30, os.path.join(self.tmp.name, "depth.txt"))
        self.assertEqual(depths, {"ref": [0] * 20, "other": [0, 0, 0]})


class OneDefinition(unittest.TestCase):

    def test_lofreq_is_run_with_the_counts_cutoff_and_read_filter(self):
        # lofreq counts only proper pairs unless --use-orphan; the count keeps to the same (#344 may change it).
        self.assertEqual(usabledepth.lofreq_options(30), ["-q", "30", "-Q", "30"])

    def test_snp_calling_runs_lofreq_with_them(self):
        with open(os.path.join(REPO, "src", "scripts", "utils", "snpcallingpipeline.py")) as fh:
            source = fh.read()
        self.assertTrue("usabledepth.lofreq_options(settings.base_quality)" in source, "lofreq isn't given them")
        self.assertFalse('"-q", str(settings.base_quality)' in source, "lofreq is given its own")


if __name__ == "__main__":
    unittest.main()
