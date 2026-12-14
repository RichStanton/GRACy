"""#300: a gene whose early stop is accepted is cut there, on either strand, with any number of exons.

Three copies of the cutting code gave a minus-strand gene 4 bases (its loop over the exons overwrote the
stop's position), and a plus-strand gene of several exons a GFF one base too long for each exon before the
cut. One of them also went on past a rejected stop, to a later one it could accept.
"""
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS)
sys.path.insert(0, os.path.join(os.path.dirname(TESTS), "src", "scripts", "utils"))
import annotationpipeline as ap  # noqa: E402
import test_annotationpipeline as t  # noqa: E402


def features(exons):
    """The exons as the GFF gives them: the writer adds the stop codon to the last one read."""
    exons = [list(e) for e in exons]
    if exons[0][2] == "+":
        exons[-1][1] += 3
    else:
        exons[0][0] -= 3
    return [tuple(e[:2]) for e in exons]


class CuttingTheExons(unittest.TestCase):
    """Three exons of 30, 20 and 40 bases, as read; the gene's stop codon follows the last."""

    LENGTHS = (30, 20, 40)

    def exons(self, strand, lengths=LENGTHS):
        # 100 bases apart; the minus strand's first exon, as read, is the last on the genome
        placed, start = [], 1001
        for n in (lengths if strand == "+" else reversed(lengths)):
            placed.append((start, start + n - 1, strand))
            start += n + 100
        return placed

    def kept(self, strand, length, lengths=LENGTHS):
        """The GFF's exon lengths, as read, after the cut; each must begin where its exon began."""
        before = self.exons(strand, lengths)
        after = features(ap._cut_exons(before, length))
        as_read = after if strand == "+" else after[::-1]
        originals = before if strand == "+" else before[::-1]
        for new, old in zip(as_read, originals):
            self.assertEqual(new[0] if strand == "+" else new[1], old[0] if strand == "+" else old[1])
        return [end - start + 1 for start, end in as_read]

    def check(self, length, expected, lengths=LENGTHS):
        for strand in "+-":
            with self.subTest(strand=strand):
                self.assertEqual(self.kept(strand, length, lengths), expected)

    def test_one_exon(self):
        self.check(60, [60], lengths=(90,))

    def test_the_last_codon_before_the_normal_stop(self):
        self.check(90, [90], lengths=(90,))
        self.check(90, [30, 20, 40])

    def test_in_the_first_exon(self):
        self.check(12, [12])

    def test_in_the_middle_exon(self):
        self.check(42, [30, 12])

    def test_in_the_last_exon(self):
        self.check(75, [30, 20, 25])

    def test_ending_an_exon(self):
        self.check(30, [30])

    def test_starting_an_exon(self):
        self.check(33, [30, 3])

    def test_split_between_two_exons(self):
        self.check(51, [30, 20, 1])     # two bases of the stop before the splice, one after
        self.check(33, [31, 2], lengths=(31, 59))

    def test_an_exon_shorter_than_the_stop_codon(self):
        self.check(33, [31, 1, 1], lengths=(31, 1, 58))

    def test_the_exons_given_arent_changed(self):
        exons = self.exons("-")
        ap._cut_exons(exons, 42)
        self.assertEqual(exons, self.exons("-"))


class FakeRecord:
    def __init__(self, seq):
        self.seq = seq


class TheCheck(unittest.TestCase):
    """The first early stop decides: accepted, the gene is cut there; rejected, it is interrupted."""

    EXONS = [(101, 190, "+")]

    def check(self, cds, *models):
        return ap._check_early_stop(cds, self.EXONS, "X", {str(i): FakeRecord(m) for i, m in enumerate(models)})

    def test_no_early_stop(self):
        cds = "ATG" + "GCT" * 29 + "TAA"
        self.assertEqual(self.check(cds, "M" + "A" * 29), (cds, self.EXONS, None))

    def test_accepted(self):
        cds = "ATG" + "GCT" * 25 + "TGA" + "GCT" * 3 + "TAA"
        self.assertEqual(self.check(cds, "M" + "A" * 29),
                         ("ATG" + "GCT" * 25 + "TGA", [(101, 178, "+")], ap.CUT))

    def test_rejected(self):
        cds = "ATG" + "GCT" * 5 + "TGA" + "GCT" * 23 + "TAA"
        self.assertEqual(self.check(cds, "M" + "A" * 29), (cds, self.EXONS, ap.INTERRUPTED))

    def test_the_search_never_goes_past_a_rejected_stop(self):
        # the second stop would be accepted: 25 of the model's 29 residues before it
        cds = "ATG" + "GCT" * 5 + "TGA" + "GCT" * 19 + "TAG" + "GCT" * 3 + "TAA"
        self.assertEqual(self.check(cds, "M" + "A" * 29), (cds, self.EXONS, ap.INTERRUPTED))


# A gene of 10 codons whose ninth is a stop, as read: 8 of the model's 10 residues are enough (80%).
EARLY = "ATG" + "GCT" * 7 + "TAG" + "GCT" + "TAA"


class TheWholeGeneStep(t.AMissingGene):
    LINE = "- Ends at an early stop codon: 8 aa, where the best-matching known version (A1) has 10"

    def annotated(self, strand, a_read=EARLY, **tools):
        sequence, span = t.strand_genome(strand, a_read)
        ctx, read = self.annotate("found", sequence=sequence, span=span, strand=strand, **tools)
        self.assertEqual(ctx.warnings, [])   # the batch summary is #302's
        return sequence, read

    def assertCut(self, strand, sequence, read):
        cds = read["cds"].split(">A ")[1].splitlines()[1] if ">A " in read["cds"] else None
        self.assertEqual(cds, EARLY[:27])
        parts = [line.split("\t") for line in read["gff"].splitlines() if "ID=A_cds" in line]
        spans = sorted((int(f[3]), int(f[4])) for f in parts)
        if strand == "+":
            placed = "".join(sequence[start - 1:end] for start, end in spans)
        else:
            placed = "".join(t.reverse_complement(sequence[start - 1:end]) for start, end in reversed(spans))
        self.assertEqual(placed, EARLY[:27], "the GFF's positions don't spell the CDS")

    def test_the_first_pass(self):
        for strand in "+-":
            with self.subTest(strand=strand):
                self.setUp()
                sequence, read = self.annotated(strand)
                self.assertCut(strand, sequence, read)
                self.assertIn("A valid ORF has been found for gene A!\n" + self.LINE + "\n", read["warn"])

    def test_several_exons(self):
        plain = "insertions 0 ; deletions 0"
        for strand in "+-":
            with self.subTest(strand=strand):
                self.setUp()
                sequence, read = self.annotated(strand, attributes={("A", False): [plain] * 4})
                self.assertCut(strand, sequence, read)

    def test_the_refinement_writes_the_line_too(self):
        # The first pass's model starts 6 codons late, so its start is refined too far and the refinement
        # decides. That finds the whole gene and searches for nothing, so it writes only its outcome: the
        # line goes with that.
        for strand in "+-":
            with self.subTest(strand=strand):
                self.setUp()
                sequence, span = t.strand_genome(strand, EARLY)
                start, end = span["A"]
                late = (start + 18, end) if strand == "+" else (start, end - 18)

                class Tools(t.CannedTools):
                    def run(self, tool, *args, **kwargs):
                        self.span = dict(span, A=span["A"] if "--refine" in args else late)
                        return super().run(tool, *args, **kwargs)
                real, t.CannedTools = t.CannedTools, Tools
                self.addCleanup(setattr, t, "CannedTools", real)
                _, read = self.annotate("found", sequence=sequence, span=span, strand=strand)
                t.CannedTools = real
                self.assertCut(strand, sequence, read)
                self.assertIn("A valid ORF for gene A after prediction refinement!\n" + self.LINE + "\n\n", read["warn"])
                self.assertNotIn("Searching nearby", read["warn"])

    def test_an_incomplete_gene_is_cut_too(self):
        # The only model with a hit has 40 residues, so the gene is incomplete; A2, without one, has 10
        for strand in "+-":
            with self.subTest(strand=strand):
                self.setUp()
                sequence, read = self.annotated(strand, a_model_length=40, a_models={"A2": 10})
                self.assertCut(strand, sequence, read)
                self.assertIn("An incomplete ORF for gene A after prediction refinement!\n"
                              + self.LINE.replace("has 10", "has 40") + "\n\n", read["warn"])

    def test_a_normal_gene_has_no_line(self):
        for strand in "+-":
            with self.subTest(strand=strand):
                self.setUp()
                _, read = self.annotated(strand, "ATG" + "GCT" * 9 + "TAA")
                self.assertNotIn("early stop", read["warn"])

    def test_a_rejected_stop_has_the_old_line_only(self):
        for strand in "+-":
            with self.subTest(strand=strand):
                self.setUp()
                _, read = self.annotated(strand, "ATG" + "GCT" * 3 + "TAG" + "GCT" * 5 + "TAA")
                self.assertIn("- The coding sequence is interrupted by a stop codon\n", read["warn"])
                self.assertNotIn("early stop", read["warn"])


# Only this file's tests: AMissingGene's own run in test_annotationpipeline.
for _name in [n for n in dir(t.AMissingGene) if n.startswith("test_")]:
    setattr(TheWholeGeneStep, _name, None)


if __name__ == "__main__":
    unittest.main()
