"""#303: lowercase sequence gives the same results as capitals.

Annotation compares codons in capitals, so a plus-strand gene in lowercase had no start or stop codon, and
an early stop in it was missed. GRACy's own assemblies could have lowercase: GapFiller writes the bases of
an overlap it joins that way. SNP calling's effects said `N_containing_codon` for a codon partly in
lowercase. GapFiller now writes capitals, and the other two read their sequences as capitals.
"""
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

from Bio.Seq import Seq

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
import annotationpipeline as ap  # noqa: E402
import batch  # noqa: E402
import toolrunner  # noqa: E402

RUNNER = toolrunner.ToolRunner(REPO + "/")
PERL, BWA = RUNNER.argv("perl")[0], RUNNER.argv("bwa")[0]
MAKEBLASTDB = RUNNER.argv("makeblastdb")[0]
GAPFILLER = os.path.join(REPO, "src", "scripts", "assembly", "utils", "GapFiller")
POLYAN = os.path.join(REPO, "src", "scripts", "snpCalling", "utils", "polyAn.py")
MODELS = os.path.join(REPO, "src", "scripts", "annotation", "proteinDB")


class Folder(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="lowercase_")
        self.addCleanup(shutil.rmtree, self.dir)

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as fh:
            fh.write(text.encode())
        return path


class AnnotationsCopyOfTheGenome(Folder):
    """The copy every tool gets is in capitals; its name line and the user's file are as they were."""

    def setUp(self):
        super().setUp()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.dir)

    def test_only_the_sequence_lines_change(self):
        for end in ("\n", "\r\n", "\r"):
            with self.subTest(end=end):
                text = end.join([">My strain é one", "acgtNNnn", "ACgt", "", "ttag"])
                genome = self.write("user.fasta", text)
                copy = ap._input_copy(batch.SampleContext("user.fasta"), genome)
                with open(copy, "rb") as fh:
                    self.assertEqual(fh.read().decode(),
                                     end.join([">My strain é one", "ACGTNNNN", "ACGT", "", "TTAG"]))
                with open(genome, "rb") as fh:
                    self.assertEqual(fh.read().decode(), text)


@unittest.skipUnless(os.path.exists(MAKEBLASTDB), "toolchain not installed (src/condaCurrent)")
class AnnotatingALowercaseGene(Folder):
    """Merlin's UL53 (plus strand, 77086-78213 without its stop), annotated alone with the real tools."""

    START, END = 77086, 78213

    def annotate(self, sequence):
        work = tempfile.mkdtemp(dir=self.dir)
        db = os.path.join(work, "install", "src", "scripts", "annotation", "proteinDB")
        os.makedirs(db)
        shutil.copy(os.path.join(MODELS, "UL53_models.fasta"), db)
        with open(os.path.join(work, "user.fasta"), "w") as fh:
            fh.write(">Merlin_g\n%s\n" % sequence)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(work)
        ctx = batch.SampleContext("user.fasta")
        names = ("g_annotation.gff", "g_annotationWarnings.txt", "g_cds.fasta", "log", "g_proteins.fasta")
        gff, warn, cds, log, proteins = files = [open(name, "w") for name in names]
        quiet = type("QuietLog", (), {"record": lambda self, *a, **k: None})()
        copy = ap._input_copy(ctx, "user.fasta")
        ap._gene_models(ctx, copy, [], "user.fasta", gff, warn, cds, log, toolrunner.ToolRunner(REPO + "/", log=quiet),
                        os.path.join(work, "install") + "/", lambda *_: None)
        ap._proteins(ctx, "g", gff, warn, cds, proteins)
        read = {}
        for fh in files:
            fh.close()
            with open(fh.name) as done:
                read[fh.name] = done.read()
        return read

    def check(self, genome, *expected):
        capitals = self.annotate(genome)
        for text in expected:
            self.assertIn(text, capitals["g_annotationWarnings.txt"])
        start, end = self.START - 1, self.END + 3
        for name, (a, b) in {"the gene": (start, end), "the start codon": (start, start + 3),
                             "the stop codon": (end - 3, end), "everything": (0, len(genome))}.items():
            with self.subTest(lowercase=name):
                self.assertEqual(self.annotate(genome[:a] + genome[a:b].lower() + genome[b:]), capitals)
        return capitals

    def genome(self):
        with open(os.path.join(REPO, "data", "merlinReference", "hcmv_genome.fasta")) as fh:
            return "".join(line.strip() for line in fh if not line.startswith(">"))

    def test_a_whole_gene(self):
        read = self.check(self.genome(), "A valid ORF has been found for gene UL53!")
        self.assertNotIn("misc_feature", read["g_annotation.gff"])
        self.assertIn(">UL53", read["g_proteins.fasta"])

    def test_an_early_stop(self):
        at = self.START - 1 + 3 * 149
        genome = self.genome()
        read = self.check(genome[:at] + "TAA" + genome[at + 3:], "Gene UL53 is a pseudogene!", "149 aa")
        self.assertNotIn(">UL53", read["g_proteins.fasta"])


class SnpEffects(Folder):
    """Gene P is at 101-115 on the plus strand, gene M at 201-215 on the minus; both read ATGGCTTGGAAATAA.
    Since #330 their codons are read from the reference genome."""

    CDS = "ATGGCTTGGAAATAA"

    def effects(self, cds, *snps):
        """The effect rows of SNPs (position, reference base, new base), by gene and position."""
        fasta = self.write("ref.fasta", ">g\n%s\n" % ("C" * 100 + cds + "C" * 85 + str(Seq(cds).reverse_complement())
                                                    + "C" * 20))
        gff = self.write("a.gff", "".join(
            "g\tGRACy\t%s\t%d\t%d\t.\t%s\t.\tID=%s;Name=%s;\n" % (kind, start, start + 14, strand, name, name)
            for name, start, strand in (("P", 101, "+"), ("M", 201, "-")) for kind in ("gene", "CDS")))
        vcf = self.write("s.vcf", "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n" + "".join(
            "g\t%d\t.\t%s\t%s\t99\tPASS\tDP=20;DP4=5,5,5,5\n" % snp for snp in snps))
        done = subprocess.run([sys.executable, POLYAN, self.write("list", vcf + "\n"), fasta, gff], cwd=self.dir,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stdout)
        with open(vcf + "_snpEffect.txt") as fh:
            return [line.rstrip("\n").split("\t")[-4:] for line in fh][1:]

    # GCT (codon 2) to GAT: P's base 105 C>A, M's base 211 G>T. TGG (codon 3) to TGT: 109 G>T, 207 C>A.
    SNPS = ((105, "C", "A"), (211, "G", "T"), (109, "G", "T"), (207, "C", "A"))
    CHANGES = [["GCT", "GAT", "A", "D"]] * 2 + [["TGG", "TGT", "W", "C"]] * 2

    def test_lowercase_codons_get_their_amino_acids(self):
        for name, cds in {"capitals": self.CDS, "all lowercase": self.CDS.lower(),
                          "partly": "ATGgCTTgGAAATAA", "the changed bases": "ATGGcTTGgAAATAA"}.items():
            with self.subTest(name):
                self.assertEqual(self.effects(cds, *self.SNPS), self.CHANGES)

    def test_a_codon_with_an_n_is_still_reported_as_one(self):
        for n in "Nn":
            with self.subTest(n=n):
                self.assertEqual(self.effects("ATGGC%sTGGAAATAA" % n, *self.SNPS[:2]),
                                 [["GCN", "GAN", "N_containing_codon", "N_containing_codon"]] * 2)


@unittest.skipUnless(os.path.exists(PERL) and os.path.exists(BWA), "toolchain not installed (src/condaCurrent)")
class GapFillerWritesCapitals(Folder):
    """A made-up scaffold with a 40-base gap, and reads across it. GapFiller extends both ends into the gap
    and joins them by their 10-base overlap, which it writes in lowercase. (An overlap found before any
    extension comes out in capitals: it is read back from the original end.)"""

    def test_a_gap_closed_by_an_overlap(self):
        rng = random.Random(303)
        genome = "".join(rng.choice("ACGT") for _ in range(1000))
        self.write("scaf.fa", ">s1\n%s\n" % (genome[:480] + "N" * 40 + genome[520:]))
        pairs = [genome[at:at + 300] for at in range(0, 701, 5)]
        for name, reads in (("r_1.fq", [pair[:60] for pair in pairs]),
                            ("r_2.fq", [ap.reverse_complement(pair[-60:]) for pair in pairs])):
            self.write(name, "".join("@r%d\n%s\n+\n%s\n" % (i, read, "I" * 60) for i, read in enumerate(reads)))
        self.write("lib.txt", "lib1 bwa r_1.fq r_2.fq 300 0.25 FR\n")
        done = subprocess.run([PERL, GAPFILLER, "-B", BWA, "-l", "lib.txt", "-s", "scaf.fa", "-b", "out"],
                              cwd=self.dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120,
                              universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stdout)
        with open(os.path.join(self.dir, "out", "out.gapfilled.final.fa")) as fh:
            name, *lines = fh.read().split("\n")
        self.assertEqual(name, ">s1")
        self.assertEqual("".join(lines), genome)
        with open(os.path.join(self.dir, "out", "out.filled.final.txt")) as fh:
            self.assertRegex(fh.read(), r"merged=10\t.*closed=yes")   # so it was an overlap that closed it


if __name__ == "__main__":
    unittest.main()
