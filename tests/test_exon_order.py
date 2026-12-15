"""#342: a gene's exons are put together in the genome's order, whatever the number of digits in their
positions.

exonerate's exons were sorted by their end position as text, so an exon ending at 10,005 came before one
ending at 9,995. A gene with exons on both sides of position 10,000 or 100,000 was joined in the wrong
order: its CDS, protein and GFF were wrong, and it was usually called a pseudogene. No gene in Merlin
crosses either boundary, but a genome laid out differently can move one there.
"""
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS)
import test_annotationpipeline as t  # noqa: E402
from test_gene_ends import BothFilesAgree, GENE, VALID, REFINED  # noqa: E402

READ = GENE + "TAA"   # A as read: the model's 30 bases, then its stop


def across(boundary, strand, parts):
    """t.strand_genome's genome, with gene A moved so that its first exon ends at `boundary` - 1 and the
    others after it. CannedTools cuts A's 30 bases into `parts` equal exons."""
    sequence, span = t.strand_genome(strand, READ)
    start = span["A"][0]
    pad = "C" * (boundary - 30 // parts - start)
    head = 39   # B, and the bases around it, before A
    sequence = sequence[:head] + pad + sequence[head:]
    return sequence, dict(span, A=(span["A"][0] + len(pad), span["A"][1] + len(pad)))


class ExonsAcrossADigitBoundary(BothFilesAgree):

    def check_across(self, boundary, late=False):
        for strand in "+-":
            for parts in (2, 3):
                with self.subTest(boundary=boundary, strand=strand, exons=parts):
                    sequence, span = across(boundary, strand, parts)
                    start, end = span["A"]
                    self.assertEqual(start + 30 // parts, boundary)   # the first exon ends just before it
                    outcome, cds, placed = self.run_with((sequence, span), strand, parts, late)
                    self.assertEqual((outcome, cds, placed), (REFINED if late else VALID, READ, READ))
                    self.assertEqual(t.ap.translate_cds(cds, "A"), "M" + "A" * 9 + "*")

    def test_across_10000(self):
        self.check_across(10000)

    def test_across_100000(self):
        self.check_across(100000)

    def test_across_10000_in_the_refinement(self):
        self.check_across(10000, late=True)


if __name__ == "__main__":
    unittest.main()
