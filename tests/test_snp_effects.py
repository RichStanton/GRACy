"""#330: what each SNP does to a gene's protein (snpCalling/utils/polyAn.py), and the check that the
annotation, the coding sequences and the reference genome belong together.

The exons of a minus-strand gene were counted from the genome's first, not the gene's, so every effect in
a minus-strand gene with introns was wrong. A SNP at a gene's first or last base had no effect at all, the
effects file had no name for its first column, and a gene whose positions and coding sequence differed in
length crashed the script. The codons now come from the reference genome, at the annotation's positions.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS)
import test_snpcallingpipeline as t  # noqa: E402
from test_snpcallingpipeline import scp  # noqa: E402

POLYAN = os.path.join(REPO, "src", "scripts", "snpCalling", "utils", "polyAn.py")
COMPLEMENT = str.maketrans("ACGT", "TGCA")


def reverse(seq):
    return seq.translate(COMPLEMENT)[::-1]


# Read from start to stop: M A W K C stop.
CDS = "ATGGCTTGGAAATGCTAA"
EXONS = (4, 7, 7)                      # ATGG | CTTGGAA | ATGCTAA: GCT and AAA are each split by an intron
BEFORE, INTRON, AFTER = "CCTTCCTTCC", "GTCCCCAG", "TTCCTTCCTT"


def gene_region(cds=CDS, exons=EXONS):
    """(sequence, exon spans) of the gene on the plus strand, 1-based within the region."""
    sequence, spans, at = BEFORE, [], 0
    for n, length in enumerate(exons):
        if n:
            sequence += INTRON
        spans.append((len(sequence) + 1, len(sequence) + length))
        sequence += cds[at:at + length]
        at += length
    return sequence + AFTER, spans


def made_up(genes):
    """A genome of `genes`, [(name, strand, coding sequence, exon lengths)]: (sequence, {name: spans in
    genome order}, {(name, n): the genome position of the gene's base n})."""
    genome, placed, base = "", {}, {}
    for name, strand, cds, exons in genes:
        region, spans = gene_region(cds, exons)
        positions = [p for a, b in spans for p in range(a, b + 1)]
        if strand == "-":
            size = len(region)
            region, spans = reverse(region), sorted((size + 1 - b, size + 1 - a) for a, b in spans)
            positions = [size + 1 - p for p in positions]
        placed[name] = [(a + len(genome), b + len(genome)) for a, b in spans]
        base.update({(name, n): p + len(genome) for n, p in enumerate(positions, 1)})
        genome += region
    return genome, placed, base


GENES = [("P3", "+", CDS, EXONS), ("M3", "-", CDS, EXONS), ("P1", "+", CDS, (18,)), ("M1", "-", CDS, (18,))]
STRAND = {name: strand for name, strand, _, _ in GENES}


def gff_text(placed, strand=STRAND, record="g"):
    lines = []
    for name, spans in placed.items():
        line = record + "\tGRACy\t%s\t%d\t%d\t.\t" + strand[name] + "\t.\tID=" + name + "_%s;Name=" + name + ";\n"
        lines.append(line % ("gene", spans[0][0], spans[-1][1], "gene"))
        lines.append(line % ("mRNA", spans[0][0], spans[-1][1], "mRNA"))
        lines += [line % ("CDS", a, b, "cds") for a, b in spans]
    return "".join(lines)


class Effects(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="effects_")
        self.addCleanup(shutil.rmtree, self.dir)
        self.genome, self.placed, self.base = made_up(GENES)

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def effects(self, snps, genome=None, gff=None):
        """(column names, rows) for `snps`, [(position, new base)] on the genome's plus strand."""
        genome = genome or self.genome
        vcf = self.write("s.vcf", "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n" + "".join(
            "g\t%d\t.\t%s\t%s\t99\tPASS\tDP=20;DP4=5,5,5,5\n" % (pos, genome[pos - 1].upper(), new) for pos, new in snps))
        done = subprocess.run([sys.executable, POLYAN, self.write("list", vcf + "\n"),
                               self.write("ref.fasta", ">g\n%s\n" % genome),
                               self.write("a.gff", gff or gff_text(self.placed))],
                              cwd=self.dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stdout)
        with open(vcf + "_snpEffect.txt") as fh:
            names, *rows = [line.rstrip("\n").split("\t") for line in fh]
        return names, rows

    def in_gene(self, name, changes):
        """The rows' [place in the gene, codon, new codon, amino acid, new one] for `changes`, {place in the
        gene: new base as the gene reads}."""
        snps = [(self.base[name, n], new if STRAND[name] == "+" else new.translate(COMPLEMENT))
                for n, new in changes.items()]
        rows = self.effects(snps)[1]
        self.assertEqual([(r[0], int(r[1]), r[2]) for r in rows], [(name, pos, STRAND[name]) for pos, _ in snps])
        return [[int(r[3])] + r[8:] for r in rows]

    def test_every_exon_of_every_gene(self):
        changes = {5: "A", 8: "C", 12: "C", 14: "A"}   # 5 and 12 are in codons split by an intron
        expected = [[5, "GCT", "GAT", "A", "D"], [8, "TGG", "TCG", "W", "S"], [12, "AAA", "AAC", "K", "N"],
                    [14, "TGC", "TAC", "C", "Y"]]
        for name in STRAND:
            with self.subTest(gene=name):
                self.assertEqual(self.in_gene(name, changes), expected)

    def test_each_base_of_the_split_codons(self):
        for name in STRAND:
            with self.subTest(gene=name):
                self.assertEqual([r[0:3] for r in self.in_gene(name, {4: "T", 5: "T", 6: "G", 10: "T", 11: "T", 12: "T"})],
                                 [[4, "GCT", "TCT"], [5, "GCT", "GTT"], [6, "GCT", "GCG"],
                                  [10, "AAA", "TAA"], [11, "AAA", "ATA"], [12, "AAA", "AAT"]])

    def test_the_first_and_last_base(self):
        for name in STRAND:
            with self.subTest(gene=name):
                self.assertEqual(self.in_gene(name, {1: "T", 18: "T"}),
                                 [[1, "ATG", "TTG", "M", "L"], [18, "TAA", "TAT", "*", "Y"]])

    def test_the_bases_are_given_as_the_gene_reads(self):
        row = self.effects([(self.base["M3", 5], "T")])[1][0]   # GCT to GAT: C to A in the gene
        self.assertEqual(row[6:8], ["C", "A"])
        self.assertEqual(row[4:6], ["50.0", "20.0"])

    def test_no_effect_outside_the_exons(self):
        first, second = self.placed["M3"][:2]
        snps = [(p, "A") for p in (first[0] - 1, first[1] + 1, second[0] - 1, self.placed["M3"][-1][1] + 1)]
        self.assertEqual(self.effects(snps)[1], [])

    def test_the_first_column_has_its_name(self):
        names, rows = self.effects([(self.base["P1", 5], "A")])
        self.assertEqual(names, ["Gene", "Position", "Strand", "RelativePosition", "Frequency", "Coverage", "RefBase",
                                 "TargetBase", "RefCodon", "TargetCodon", "RefAA", "TargetAA"])
        self.assertEqual(len(rows[0]), len(names))

    def test_two_genes_at_one_place_both_get_their_effect(self):
        gff = gff_text({"X": self.placed["P1"], "Y": self.placed["P1"]}, {"X": "+", "Y": "+"})
        self.assertEqual([r[0] for r in self.effects([(self.base["P1", 5], "A")], gff=gff)[1]], ["X", "Y"])

    def test_lowercase_and_n(self):
        pos = self.base["M3", 5]
        self.assertEqual(self.effects([(pos, "T")], genome=self.genome.lower())[1][0][8:], ["GCT", "GAT", "A", "D"])
        n = self.base["M3", 6]
        for letter in "Nn":
            genome = self.genome[:n - 1] + letter + self.genome[n:]
            self.assertEqual(self.effects([(pos, "T")], genome=genome)[1][0][8:],
                             ["GCN", "GAN", "N_containing_codon", "N_containing_codon"])

    def test_a_gene_outside_the_genome_has_no_effects(self):
        size = len(self.genome)
        gff = gff_text(dict(self.placed, FAR=[(size - 3, size + 5)]), dict(STRAND, FAR="+"))
        rows = self.effects([(size - 2, "A"), (self.base["P1", 5], "A")], gff=gff)[1]
        self.assertEqual([r[0] for r in rows], ["P1"])

    def test_a_length_that_isnt_a_multiple_of_3_doesnt_stop_the_run(self):
        a, b = self.placed["P1"][0]
        gff = gff_text({"P1": [(a, b - 1)]})
        self.assertEqual([r[3] for r in self.effects([(b - 1, "G"), (a, "T")], gff=gff)[1]], ["17", "1"])

    def test_a_gene_without_cds_lines_is_ignored(self):
        gff = gff_text(self.placed).replace("\tCDS\t", "\tmisc_feature\t")
        self.assertEqual(self.effects([(self.base["P1", 5], "A")], gff=gff)[1], [])


class TheFilesBelongTogether(t.FakeTools):
    """Checked for each sample before any tool runs."""

    def setUp(self):
        super().setUp()
        self.genome, self.placed, _ = made_up(GENES)
        self.files = dict(reference_fasta=self.write("ref.fasta", ">g\n%s\n" % self.genome),
                          annotation_gff=self.write("a.gff", gff_text(self.placed)),
                          cds_fasta=self.write("cds.fasta", self.cds()))

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def cds(self, **changed):
        return "".join(">%s %s\n%s\n" % (name, STRAND[name], changed.get(name, CDS)) for name in STRAND
                       if changed.get(name, CDS))

    def sample(self, **files):
        """The sample's result and whether a tool ran. The fake lofreq writes no VCF, so a sample that
        passes the check fails in stage "SNP calling"."""
        if os.path.exists(self.calls):
            os.remove(self.calls)
        real, self.ctx = scp.batch.SampleContext, []
        context = lambda *a: self.ctx.append(real(*a)) or self.ctx[-1]   # noqa: E731
        scp.batch.SampleContext = context
        try:
            result = scp.call_snps_one(self.pair("a", read1=t.GOOD_1),
                                       self.settings(installation_directory=self.inst.dir, **dict(self.files, **files)),
                                       log=self.lines.append)
        finally:
            scp.batch.SampleContext = real
        return result, os.path.exists(self.calls)

    def check_passes(self, warnings, **files):
        result, ran = self.sample(**files)
        self.assertEqual((result.stage, ran), ("SNP calling", True), result.reason)
        self.assertEqual(self.ctx[-1].warnings, warnings)

    def check_refused(self, reason, **files):
        result, ran = self.sample(**files)
        self.assertEqual((result.ok, result.stage, ran), (False, "input check", False))
        self.assertIn(reason, result.reason)

    def test_files_that_belong_together(self):
        self.check_passes([])

    def test_small_letters_and_a_missing_stop_codon_are_fine(self):
        self.check_passes([], cds_fasta=self.write("c2.fasta", self.cds(P3=CDS.lower(), M3=CDS[:-3])))

    def test_another_genome(self):
        shifted = self.write("other.fasta", ">g\nA%s\n" % self.genome)
        self.check_refused("the annotation and coding sequences don't belong to this reference genome: "
                           "0 of 4 genes match", reference_fasta=shifted)

    def test_some_genes_differ(self):
        other = CDS.replace("TGG", "TGC")
        self.check_passes(["1 gene differs from the coding sequences file: M3"],
                          cds_fasta=self.write("c3.fasta", self.cds(M3=other)))
        self.check_passes(["2 genes differ from the coding sequences file: P3, M1"],   # half match: enough
                          cds_fasta=self.write("c4.fasta", self.cds(P3=other, M1=other[:-3])))
        self.check_refused("1 of 4 genes match", cds_fasta=self.write("c5.fasta", self.cds(P3=other, M1=other, P1=other)))

    def test_the_log_says_what_was_found(self):
        cds = self.write("c10.fasta", self.cds(M3=CDS[:-6]))
        self.sample(cds_fasta=cds)
        with open(self.out("a_logFile.txt")) as fh:
            self.assertIn("3 of 4 genes match their sequence in %s\n1 gene differs from the coding sequences file: M3\n"
                          % cds, fh.read())

    def test_only_a_stop_codon_may_be_missing(self):
        self.check_passes(["1 gene differs from the coding sequences file: P3"],
                          cds_fasta=self.write("c6.fasta", self.cds(P3=CDS[:-6])))

    def test_genes_that_arent_in_the_cds_file(self):
        self.check_passes(["1 gene differs from the coding sequences file: P1"],
                          cds_fasta=self.write("c7.fasta", self.cds(P1="")))
        self.check_refused("0 of 4 genes match (4 aren't in the coding sequences file)",
                           cds_fasta=self.write("c8.fasta", ">lcl|P1_1\n%s\n" % CDS))

    def test_a_gene_outside_the_genome_differs(self):
        size = len(self.genome)
        gff = gff_text(dict(self.placed, FAR=[(size - 3, size + 14)]), dict(STRAND, FAR="+"))
        self.check_passes(["1 gene differs from the coding sequences file: FAR"],
                          annotation_gff=self.write("far.gff", gff),
                          cds_fasta=self.write("c9.fasta", self.cds() + ">FAR +\n%s\n" % CDS))

    def test_an_annotation_without_cds_lines_isnt_refused(self):
        self.check_passes([], annotation_gff=self.write("none.gff", "##gff-version 3\n"))


if __name__ == "__main__":
    unittest.main()
