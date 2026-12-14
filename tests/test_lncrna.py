"""#304: the long non-coding RNAs, annotated by the real script on made-up genomes.

An RNA on the minus strand was written in `_cds.fasta` as the genome reads, not as the RNA does, though
its name line said `-` as a gene's does. And an RNA that wasn't annotated (80% of it must be found in
one stretch) was left out without a word.
"""
import os
import random
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
import annotationpipeline as ap  # noqa: E402
import batch  # noqa: E402
import toolrunner  # noqa: E402

RUNNER = toolrunner.ToolRunner(REPO + "/")
rng = random.Random(304)


def bases(n):
    return "".join(rng.choice("ACGT") for _ in range(n))


PLUS, MINUS = bases(400), bases(500)   # RNA4.9 is on the plus strand, RNA1.2 on the minus, as in Merlin
BEFORE, BETWEEN, AFTER = bases(700), bases(600), bases(800)
GENE = ">UL1 +\nATGTAA\n"


def genome(plus=PLUS, minus=MINUS):
    return BEFORE + plus + BETWEEN + ap.reverse_complement(minus) + AFTER


@unittest.skipUnless(os.path.exists(RUNNER.argv("blastn")[0]) and os.path.exists(RUNNER.argv("python3")[0]),
                     "toolchain not installed (src/condaCurrent, src/condaApp)")
class TheRNAs(unittest.TestCase):

    def annotate(self, sequence):
        """{file: text} of the CDS, GFF and warnings files after the lncRNA stage, and the summary's warnings."""
        folder = tempfile.mkdtemp(prefix="lncrna_")
        self.addCleanup(shutil.rmtree, folder)
        install = os.path.join(folder, "install", "src", "scripts")
        os.makedirs(os.path.join(install, "annotation", "proteinDB"))
        os.symlink(os.path.join(REPO, "src", "scripts", "utils"), os.path.join(install, "utils"))
        for env in os.listdir(os.path.join(REPO, "src")):
            if env.startswith("conda"):
                os.symlink(os.path.join(REPO, "src", env), os.path.join(folder, "install", "src", env))
        shutil.copy(os.path.join(REPO, "src", "scripts", "annotation", "lncRNA_annotation.py"),
                    os.path.join(install, "annotation"))
        with open(os.path.join(install, "annotation", "proteinDB", "lncRNAs.fasta"), "w") as fh:
            fh.write(">RNA4.9\n%s\n>RNA1.2\n%s\n" % (PLUS, MINUS))
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder)
        for name, text in (("genome.fasta", ">g\n%s\n" % sequence), ("s_cds.fasta", GENE), ("s_annotation.gff", ""),
                           ("s_annotationWarnings.txt", "A valid ORF has been found for gene UL1!\n\n")):
            with open(name, "w") as fh:
                fh.write(text)
        ctx = batch.SampleContext("s")
        ctx.warnings.append("1 pseudogene: UL1")
        ap._lncrna(ctx, "genome.fasta", "s", toolrunner.ToolRunner(REPO + "/", log=QuietLog()),
                   os.path.join(folder, "install") + "/")
        self.assertEqual([n for n in os.listdir(folder) if n.startswith("lncRNA140875")], [])
        read = {}
        for name in ("cds.fasta", "annotation.gff", "annotationWarnings.txt"):
            with open("s_" + name) as fh:
                read[name] = fh.read()
        return read, ctx.warnings

    def sequences(self, read):
        records = read["cds.fasta"].split(">")[1:]
        return {r.split("\n")[0]: r.split("\n", 1)[1].strip() for r in records[1:]}   # the first is UL1's

    def test_each_rna_is_written_as_it_reads(self):
        read, _ = self.annotate(genome())
        self.assertTrue(read["cds.fasta"].startswith(GENE))
        self.assertEqual(self.sequences(read), {"RNA4.9 +": PLUS, "RNA1.2 -": MINUS})
        self.assertIn("\tlncRNA\t701\t1100\t.\t+\t", read["annotation.gff"])
        self.assertIn("\tlncRNA\t1701\t2200\t.\t-\t", read["annotation.gff"])

    def test_the_genome_in_the_other_direction(self):
        read, _ = self.annotate(ap.reverse_complement(genome()))
        self.assertEqual(self.sequences(read), {"RNA4.9 -": PLUS, "RNA1.2 +": MINUS})

    def left_out(self, sequence, paragraphs, warning):
        read, warnings = self.annotate(sequence)
        self.assertEqual(read["annotationWarnings.txt"],
                         "A valid ORF has been found for gene UL1!\n\n" + "".join(p + "\n\n" for p in paragraphs))
        self.assertEqual(warnings, ["1 pseudogene: UL1"] + warning)   # after the other phrases
        return read

    def test_nothing_is_said_when_every_rna_is_found(self):
        self.left_out(genome(), [], [])

    def test_too_little_of_an_rna(self):
        for name, sequence in (("as it is", genome(minus=MINUS[:250])),
                               ("reversed", ap.reverse_complement(genome(minus=MINUS[:250])))):
            with self.subTest(name):
                read = self.left_out(sequence, ["RNA1.2 was left out: the longest stretch found is 50% of it (80% needed)"],
                                     ["1 RNA not annotated: RNA1.2"])
                self.assertNotIn("RNA1.2", read["cds.fasta"] + read["annotation.gff"])
                self.assertIn("RNA4.9", read["cds.fasta"])

    def test_no_match(self):
        # poly-A: blastn always finds some short chance match in random sequence
        self.left_out("A" * 3000 + PLUS, ["RNA1.2 was left out: no match was found"], ["1 RNA not annotated: RNA1.2"])

    def test_several(self):
        self.left_out("A" * 3000, ["RNA1.2 was left out: no match was found", "RNA4.9 was left out: no match was found"],
                      ["2 RNAs not annotated: RNA1.2, RNA4.9"])


class QuietLog:
    def record(self, *args, **kwargs):
        pass


if __name__ == "__main__":
    unittest.main()
