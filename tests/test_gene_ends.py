"""#324: a gene's positions in the GFF and its sequence in the CDS file cover the same bases. They end with
the stop codon if one was found, and where the alignment ends if not.

Pseudogenes' positions lacked the stop codon, the CDS file lacked any that had to be searched for, and
with none found the CDS file had the 3 bases after the alignment, whatever they were. A gene that ended at
the genome's edge without a stop failed the genome.
"""
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TESTS)
import test_annotationpipeline as t  # noqa: E402
from test_annotationpipeline import ap  # noqa: E402

PLAIN_EXON = "insertions 0 ; deletions 0"
GENE = "ATG" + "GCT" * 9                                          # the model's 10 codons
BROKEN = "ATG" + "GCT" * 3 + "TAG" + "GCT" * 5                    # the same, interrupted
NO_STOP = "GCT" * 45                                              # longer than the stop search's window
VALID = "A valid ORF has been found for gene A!"
REFINED = "A valid ORF for gene A after prediction refinement!"
INCOMPLETE = "An incomplete ORF for gene A after prediction refinement!"
PSEUDOGENE = "Gene A is a pseudogene!"


class BothFilesAgree(t.AMissingGene):

    def run_with(self, genome, strand, parts=1, late=False):
        """What's read of gene A: (outcome line, CDS, the bases at its GFF positions). `late`: the first
        pass's model starts 6 codons late, so the refinement decides."""
        self.setUp()
        sequence, span = genome
        start, end = span["A"]
        first = ((start + 18, end) if strand == "+" else (start, end - 18)) if late else span["A"]

        class Tools(t.CannedTools):
            def run(self, tool, *args, **kwargs):
                self.span = dict(span, A=span["A"] if "--refine" in args else first)
                return super().run(tool, *args, **kwargs)
        real, t.CannedTools = t.CannedTools, Tools
        try:
            _, read = self.annotate("found", sequence=sequence, span=span, strand=strand,
                                    attributes={("A", refining): [PLAIN_EXON] * parts for refining in (False, True)})
        finally:
            t.CannedTools = real
        cds = read["cds"].split(">A ")[1].splitlines()[1]
        with open("g_annotation.gff", "w") as fh:
            fh.write(read["gff"])
        ap._refine_gff("g")   # the GFF as delivered
        with open("g_annotation.gff") as fh:
            lines = [line.split("\t") for line in fh if "ID=A_" in line]
        spans = sorted((int(f[3]), int(f[4])) for f in lines if f[2] in ("CDS", "misc_feature"))
        self.assertEqual(len(spans), parts)
        for f in lines:
            if f[2] in ("gene", "mRNA"):
                self.assertEqual((int(f[3]), int(f[4])), (spans[0][0], spans[-1][1]))
        placed = "".join(sequence[a - 1:b] for a, b in spans)
        outcome = [l for l in read["warn"].splitlines() if "gene A" in l or "Gene A" in l]
        self.assertEqual(len(outcome), 1, read["warn"])
        return outcome[0], cds, placed if strand == "+" else t.reverse_complement(placed)

    def check(self, a_read, outcome, expected, edge=False, late=False, parts=(1, 3)):
        for strand in "+-":
            for n in parts:
                with self.subTest(strand=strand, exons=n):
                    genome = (t.mirrored_genome(strand, t.UPSTREAM_STOP, a_read, downstream_edge=True) if edge
                              else t.strand_genome(strand, a_read))
                    self.assertEqual(self.run_with(genome, strand, n, late), (outcome, expected, expected))

    def test_a_plain_gene(self):
        self.check(GENE + "TAA", VALID, GENE + "TAA")
        self.check(GENE + "TAA", REFINED, GENE + "TAA", late=True)

    def test_a_pseudogene(self):
        self.check(BROKEN + "TAA", PSEUDOGENE, BROKEN + "TAA")
        self.check(BROKEN + "TAA", PSEUDOGENE, BROKEN + "TAA", late=True)

    def test_a_stop_that_was_searched_for(self):
        for more in (1, 4):
            self.check(GENE + "GCT" * more + "TGA", VALID, GENE + "GCT" * more + "TGA")

    def test_a_pseudogene_whose_stop_was_searched_for(self):
        self.check(BROKEN + "GCT" + "TGA", PSEUDOGENE, BROKEN + "GCT" + "TGA")

    def test_no_stop_found(self):
        self.check(GENE + NO_STOP, INCOMPLETE, GENE)

    def test_a_pseudogene_with_no_stop_found(self):
        self.check(BROKEN + NO_STOP, PSEUDOGENE, BROKEN)

    def test_a_gene_cut_at_an_early_stop(self):
        cut = "ATG" + "GCT" * 7 + "TAG"   # in the last of three exons, whose first two hold 20 bases
        for strand in "+-":
            for n in (1, 3):
                with self.subTest(strand=strand, exons=n):
                    self.assertEqual(self.run_with(t.strand_genome(strand, cut + "GCT" + "TAA"), strand, n), (VALID, cut, cut))

    def test_at_the_genomes_edge(self):
        # 0, 1 or 2 bases after the alignment: no room for a stop codon
        for after in ("", "G", "GC"):
            with self.subTest(after=after):
                self.check(GENE + after, INCOMPLETE, GENE, edge=True)
                self.check(BROKEN + after, PSEUDOGENE, BROKEN, edge=True)

    def test_a_stop_codon_at_the_genomes_edge(self):
        self.check(GENE + "TAA", VALID, GENE + "TAA", edge=True)
        self.check(GENE + "GCT" + "TAA", VALID, GENE + "GCT" + "TAA", edge=True)


class AStopSplitByAnIntron(unittest.TestCase):
    """_cut_exons can leave an early stop codon across two exons, or three."""

    def test_the_last_exon_ends_with_it(self):
        for length, lengths, kept in ((51, (30, 20, 40), [30, 20, 1]), (33, (31, 59), [31, 2]),
                                      (33, (31, 1, 58), [31, 1, 1])):
            for strand in "+-":
                with self.subTest(lengths=lengths, strand=strand):
                    exons, start = [], 1001
                    for n in (lengths if strand == "+" else reversed(lengths)):
                        exons.append((start, start + n - 1, strand))
                        start += n + 100
                    cut = ap._with_stop(ap._cut_exons(exons, length))
                    sizes = [end - start + 1 for start, end, _ in cut]
                    self.assertEqual(sizes if strand == "+" else sizes[::-1], kept)


# Only this file's tests: AMissingGene's own run in test_annotationpipeline.
for _name in [n for n in dir(t.AMissingGene) if n.startswith("test_")]:
    setattr(BothFilesAgree, _name, None)


if __name__ == "__main__":
    unittest.main()
