"""#302: the batch summary names a genome's pseudogenes, incomplete genes and shortened genes, as well as
its missing genes and frameshifts; a pseudogene has its own outcome line in the warnings file, and no
protein. Before, only "missing" and "with frameshifts" were reported, so a genome full of broken genes was
"completed" without a warning, and each of them "a valid ORF" in the warnings file.
"""
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS)
sys.path.insert(0, os.path.join(os.path.dirname(TESTS), "src", "scripts", "utils"))
import annotationpipeline as ap  # noqa: E402
import batch  # noqa: E402
import test_annotationpipeline as t  # noqa: E402

PLAIN = "ATG" + "GCT" * 9 + "TAA"                                    # 10 codons, as A1 and B1
SHORTENED = "ATG" + "GCT" * 7 + "TAG" + "GCT" + "TAA"                # 8 of 10 left: valid
INTERRUPTED = "ATG" + "GCT" * 3 + "TAG" + "GCT" * 5 + "TAA"          # 4 of 10 left
LONG = "ATG" + "GCT" * 29 + "TAA"                                    # 20 codons longer than the model
LONG_SHORTENED = SHORTENED[:27] + "GCT" * 21 + "TAA"
LONG_INTERRUPTED = INTERRUPTED[:15] + "GCT" * 25 + "TAA"
NOT_3 = "ATG" + "GCT" * 8 + "GC" + "TAA"                             # 29 bases before the stop
LONG_NOT_3 = "ATG" + "GCT" * 28 + "GC" + "TAA"


class OneGeneOfEachKind(t.AMissingGene):
    """A as each kind of gene, on both strands; B is a plain gene."""

    def run_with(self, strand, a_read, **tools):
        self.setUp()
        sequence, span = t.strand_genome(strand, a_read, a_length=len(a_read) - 3)
        return self.annotate("found", sequence=sequence, span=span, strand=strand, **tools)

    def check(self, a_read, expected, **tools):
        """Checks the genome's warnings; returns what each strand's files hold."""
        out = []
        for strand in "+-":
            with self.subTest(strand=strand):
                ctx, read = self.run_with(strand, a_read, **tools)
                self.assertEqual(ctx.warnings, expected)
                out.append(read)
        self.assertEqual(len(out), 2)
        return out

    def paragraph(self, read):
        return read["warn"].split("\n\n")[-2]   # A follows B on neither strand: the loci run in order

    def test_a_plain_gene(self):
        self.check(PLAIN, [])

    def test_a_shortened_gene(self):
        self.check(SHORTENED, ["1 shortened gene: A"])

    def test_an_incomplete_gene(self):
        for read in self.check(LONG, ["1 incomplete gene: A"]):
            self.assertIn("An incomplete ORF for gene A after prediction refinement!\n", read["warn"])

    def test_an_incomplete_gene_cut_at_an_early_stop_is_incomplete(self):
        for read in self.check(LONG_SHORTENED, ["1 incomplete gene: A"]):
            self.assertIn("An incomplete ORF for gene A after prediction refinement!\n- Ends at an early stop", read["warn"])

    def test_a_pseudogene(self):
        for read in self.check(INTERRUPTED, ["1 pseudogene: A"]):
            self.assertIn("Gene A is a pseudogene!\n- The coding sequence is interrupted by an early stop codon", read["warn"])
            self.assertNotIn("ORF has been found for gene A", read["warn"])

    def test_a_length_that_isnt_a_multiple_of_3(self):
        for read in self.check(NOT_3, ["1 pseudogene: A"]):
            self.assertIn("Gene A is a pseudogene!\n- The coding sequence length is not multiple of 3\n", read["warn"])

    def test_an_incomplete_pseudogene_is_listed_once(self):
        for a_read, reason in ((LONG_INTERRUPTED, "- The coding sequence is interrupted by an early stop codon"),
                               (LONG_NOT_3, "- The coding sequence length is not multiple of 3\n")):
            for read in self.check(a_read, ["1 pseudogene: A"]):
                self.assertIn("Gene A is a pseudogene!\n" + reason, read["warn"])
                self.assertNotIn("incomplete ORF", read["warn"])

    def test_a_pseudogene_with_a_frameshift_is_under_both(self):
        self.check(INTERRUPTED, ["1 pseudogene: A", "1 locus with frameshifts: A"],
                   attributes={("A", False): [t.FRAMESHIFT]})

    def test_a_missing_gene_is_nothing_else(self):
        ctx, read = self.annotate("no hit")
        self.assertEqual(ctx.warnings, ["1 locus missing: A"])


class TheFirstPassThrownAway(t.AMissingGene):
    """The first pass's model starts 6 codons late, so the refinement decides. What the first pass would
    have said isn't reported, and the refinement's valid gene can be any kind."""

    def refined(self, strand, a_read):
        self.setUp()
        sequence, span = t.strand_genome(strand, a_read)
        start, end = span["A"]
        late = (start + 18, end) if strand == "+" else (start, end - 18)

        class Tools(t.CannedTools):
            def run(self, tool, *args, **kwargs):
                self.span = dict(span, A=span["A"] if "--refine" in args else late)
                return super().run(tool, *args, **kwargs)
        real, t.CannedTools = t.CannedTools, Tools
        try:
            return self.annotate("found", sequence=sequence, span=span, strand=strand)
        finally:
            t.CannedTools = real

    def test_the_refinement_decides(self):
        for a_read, expected, outcome in (
                (PLAIN, [], "A valid ORF for gene A after prediction refinement!\n"),
                (SHORTENED, ["1 shortened gene: A"], "A valid ORF for gene A after prediction refinement!\n"),
                (INTERRUPTED, ["1 pseudogene: A"], "Gene A is a pseudogene!\n")):
            for strand in "+-":
                with self.subTest(a_read=a_read, strand=strand):
                    ctx, read = self.refined(strand, a_read)
                    self.assertEqual(ctx.warnings, expected)
                    self.assertIn(outcome, read["warn"])


class ThePhrases(t.Batch):

    def warnings(self, **found):
        ctx = batch.SampleContext("g.fasta")
        kinds = {"pseudogenes": ap.PSEUDOGENE, "incomplete": ap.INCOMPLETE, "shortened": ap.SHORTENED,
                 "frameshifts": ap.FRAMESHIFTS}
        ap._record_genes(ctx, {kinds[k]: genes for k, genes in found.items()})
        return ctx.warnings

    def test_one_of_each(self):
        self.assertEqual(self.warnings(pseudogenes=["UL9"], incomplete=["UL74A"], shortened=["US9"], frameshifts=["UL9"]),
                         ["1 pseudogene: UL9", "1 incomplete gene: UL74A", "1 shortened gene: US9",
                          "1 locus with frameshifts: UL9"])

    def test_several_in_order_whatever_was_found_first(self):
        self.assertEqual(self.warnings(frameshifts=["RL1", "UL9"], shortened=["US9", "US7"], incomplete=["UL116", "UL74A"],
                                       pseudogenes=["RL1", "UL111A", "UL9"]),
                         ["3 pseudogenes: RL1, UL111A, UL9", "2 incomplete genes: UL116, UL74A",
                          "2 shortened genes: US9, US7", "2 loci with frameshifts: RL1, UL9"])

    def test_every_gene_is_named(self):
        genes = ["UL%d" % i for i in range(100)]
        self.assertEqual(self.warnings(pseudogenes=genes), ["100 pseudogenes: " + ", ".join(genes)])

    def test_none(self):
        self.assertEqual(self.warnings(), [])
        self.assertEqual(self.warnings(pseudogenes=[], incomplete=[], shortened=[], frameshifts=[]), [])


class TheProteinsFile(t.Batch):

    def test_pseudogenes_have_no_protein(self):
        os.chdir(self.scratch)
        cds = (">A +\nATGGCTTAA\n"
               ">B - Note: note=Stop codon interrupts coding sequence. Pseudo \nATGTAGGCTTAA\n"
               ">C + Note: . The coding sequence length is not multiple of 3Pseudo \nATGGCTGCTA\n"
               ">D -\nATGGCTGCT\n")
        with open("g_cds.fasta", "w") as fh:
            fh.write(cds)
        files = [open("g" + name, mode) for name, mode in (("_annotation.gff", "w"), ("_warnings", "w"),
                                                           ("_cds.fasta", "a"), ("_proteins.fasta", "w"))]
        ap._proteins(batch.SampleContext("g"), "g", *files)
        with open("g_proteins.fasta") as fh:
            self.assertEqual(fh.read(), ">A +\nMA*\n>D -\nMAA\n")
        with open("g_cds.fasta") as fh:
            self.assertEqual(fh.read(), cds)


class WhereTheSummaryPoints(unittest.TestCase):

    def result(self, details):
        ctx = batch.SampleContext("g.fasta")
        ctx.sample_dir = "/out"
        ctx.warnings.append("1 pseudogene: UL128")
        with open(os.devnull) as ctx.logFile:
            ctx.details = details
            return batch.record_success(ctx)

    def test_at_the_file_the_module_names(self):
        result = self.result("g.fasta_annotationWarnings.txt")
        self.assertEqual(result.log, "/out/g.fasta_annotationWarnings.txt")
        self.assertIn("  g.fasta: 1 pseudogene: UL128 (see /out/g.fasta_annotationWarnings.txt)\n",
                      batch.format_summary([result]))

    def test_at_the_log_otherwise(self):
        self.assertIsNone(batch.SampleContext("g").details)
        self.assertEqual(self.result(None).log, "/out/null")


# Only this file's tests: AMissingGene's own run in test_annotationpipeline.
for _class in (OneGeneOfEachKind, TheFirstPassThrownAway):
    for _name in [n for n in dir(t.AMissingGene) if n.startswith("test_")]:
        setattr(_class, _name, None)


if __name__ == "__main__":
    unittest.main()
