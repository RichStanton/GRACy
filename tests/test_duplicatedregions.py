"""A region in the genome twice is reported (#282): src/scripts/utils/duplicatedregions.py.

A mixed infection's genome can hold both strains' versions of a region, one after the other. Stage 6
checks the genome it delivers in two ways and warns if either finds something: 1 kb or more of Merlin
(outside its repeats) covered by two separate genome stretches, or one of the 13 hypervariable genes in
two places, by its genotypes' k-mers. Copies in opposite directions don't count: lab strains such as
AD169 really have them.

The genomes are built from Merlin and PAV11 (KJ361965.1, in hcmv_genomes.fasta), with the real blastn
and the real k-mer database; they skip where blastn isn't installed. The failure tests use a fake tool
and run everywhere.
"""

import os
import random
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_toolrunner import RunnerTestCase, toolrunner, REPO  # noqa: E402

sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
import duplicatedregions  # noqa: E402

BLASTN = os.path.join(REPO, "src", toolrunner.TOOLS["blastn"][0], "bin", "blastn")
REFERENCES = os.path.join(REPO, "data", "merlinReference")
COMPLEMENT = str.maketrans("ACGTacgt", "TGCAtgca")


def genome(name, accession=None):
    """One sequence of a FASTA file in data/merlinReference: the first, or the one with this accession."""
    seq, reading = [], False
    with open(os.path.join(REFERENCES, name)) as fh:
        for line in fh:
            if line.startswith(">"):
                if reading:
                    break
                reading = accession is None or line[1:].startswith(accession)
            elif reading:
                seq.append(line.strip())
    return "".join(seq).upper()


def opposite(seq):
    return seq.translate(COMPLEMENT)[::-1]


class QuietLog:
    def record(self, *args, **kwargs):
        pass


@unittest.skipUnless(os.path.isfile(BLASTN), "blastn not installed (%s)" % BLASTN)
class RealSequence(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.merlin = genome("hcmv_genome.fasta")
        cls.pav11 = genome("hcmv_genomes.fasta", "KJ361965")

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="duplicatedregions_")
        self.addCleanup(shutil.rmtree, self.dir)
        self.runner = toolrunner.ToolRunner(REPO + "/", log=QuietLog())

    def check(self, seq):
        path = os.path.join(self.dir, "s1_genome.fasta")
        with open(path, "w") as fh:
            fh.write(">s1\n%s\n" % seq)
        found = duplicatedregions.check_duplicates(path, self.runner)
        self.assertEqual(found.failures, [])
        return found

    def assert_not_flagged(self, seq):
        found = self.check(seq)
        self.assertEqual((found.regions, found.genes), ([], []))
        self.assertEqual(duplicatedregions.summary_warnings(found), [])
        self.assertEqual(duplicatedregions.warning_lines(found), [])

    def pav11_piece(self, start, length):
        """(piece, Merlin start, Merlin end) for a PAV11 stretch whose first and last 25 bp are Merlin's too."""
        piece = self.pav11[start - 1:start - 1 + length]
        self.assertEqual((self.merlin.count(piece[:25]), self.merlin.count(piece[-25:])), (1, 1))
        return piece, self.merlin.index(piece[:25]) + 1, self.merlin.index(piece[-25:]) + 25

    def test_both_strains_versions_of_a_region_in_a_row(self):
        piece, start, end = self.pav11_piece(64001, 2500)
        found = self.check(self.merlin[:end] + piece + self.merlin[end:])
        self.assertEqual(len(found.regions), 1)
        region = found.regions[0]
        # BLAST extends an alignment by a few bases that match by chance
        for got, expected in zip(
                (region.reference + region.first + region.second),
                (start, end, start, end, end + 1, end + len(piece))):
            self.assertAlmostEqual(got, expected, delta=15)
        self.assertEqual(found.genes, [])
        self.assertEqual(duplicatedregions.summary_warnings(found),
                         ["2.5 kb in the genome twice: possible mixed infection"])


    def test_a_variable_gene_that_merlin_doesnt_match(self):
        # PAV11's RL12 (9,790-10,940) is too unlike Merlin's for BLAST, so only its k-mers show it.
        copy = self.pav11[9789:10940]
        found = self.check(self.merlin[:11150] + copy + self.merlin[11150:])
        self.assertEqual(found.regions, [])
        self.assertEqual([(g.name, g.first.genotype, g.second.genotype) for g in found.genes],
                         [("RL12", "G8", "G1A")])
        gene = found.genes[0]
        self.assertTrue(9800 < gene.first.start < gene.first.end < 11150, gene)
        self.assertTrue(11150 < gene.second.start < gene.second.end < 11150 + len(copy), gene)
        self.assertEqual(duplicatedregions.summary_warnings(found),
                         ["RL12 in the genome twice: possible mixed infection"])

    def test_the_same_genotype_twice(self):
        # UL73's k-mers span 100 bp, so the copies are closer than MAX_SPACING; under 1 kb of Merlin.
        copy = self.merlin[106900:107500]
        found = self.check(self.merlin[:107500] + copy + self.merlin[107500:])
        self.assertEqual(found.regions, [])
        self.assertEqual([(g.name, g.first.genotype, g.second.genotype) for g in found.genes],
                         [("UL73", "G4D", "G4D")])

    def test_a_region_with_genes_names_them(self):
        copy = self.merlin[16800:19300]
        found = self.check(self.merlin[:19300] + copy + self.merlin[19300:])
        self.assertEqual(duplicatedregions.summary_warnings(found),
                         ["2.5 kb in the genome twice, including UL9 and UL11: possible mixed infection"])

    def test_merlin_with_its_own_repeats(self):
        self.assert_not_flagged(self.merlin)

    def test_a_strain_with_many_snps(self):
        # Like merlinVar: Merlin with 4,000 SNPs. (The real one is checked by --variant-reads.)
        rng = random.Random(282)
        seq = list(self.merlin)
        for i in rng.sample(range(len(seq)), 4000):
            seq[i] = rng.choice([b for b in "ACGT" if b != seq[i]])
        self.assert_not_flagged("".join(seq))

    def test_just_under_1_kb(self):
        piece, _, end = self.pav11_piece(64001, 950)
        self.assert_not_flagged(self.merlin[:end] + piece + self.merlin[end:])

    def test_a_copy_in_the_opposite_direction(self):
        copy = opposite(self.merlin[16800:19300])
        self.assert_not_flagged(self.merlin[:19300] + copy + self.merlin[19300:])

    def test_ad169_which_has_a_region_twice_in_opposite_directions(self):
        self.assert_not_flagged(genome("hcmv_genomes.fasta", "X17403"))


class CantRun(RunnerTestCase):
    """The genome is already delivered: a check that can't run says so, and doesn't raise."""

    def setUp(self):
        super().setUp()
        os.symlink(os.path.join(REPO, "data"), os.path.join(self.inst.root, "data"))
        self.inst.tool("condaTools", "blastn", 'echo "BLAST engine error: out of memory" >&2; exit 3')
        self.runner = toolrunner.ToolRunner(self.inst.dir, tools={"blastn": ("condaTools", "blastn")}, log=QuietLog())
        self.genome = os.path.join(self.work, "s1_genome.fasta")

    def write(self, seq):
        with open(self.genome, "w") as fh:
            fh.write(">s1\n%s\n" % seq)

    def kmer_database(self):
        target = os.path.join(self.inst.root, duplicatedregions.KMER_DATABASE)
        os.makedirs(os.path.dirname(target))
        shutil.copy(os.path.join(REPO, duplicatedregions.KMER_DATABASE), target)

    def test_neither_check(self):
        self.write("ACGT")
        found = duplicatedregions.check_duplicates(self.genome, self.runner)
        self.assertEqual((found.regions, found.genes, len(found.failures)), ([], [], 2))
        self.assertEqual(duplicatedregions.summary_warnings(found), ["duplicated regions not checked"])
        lines = duplicatedregions.warning_lines(found)
        self.assertIn("could not check against Merlin (blastn exited 3)\n", lines)
        self.assertIn("could not check by genotype (FileNotFoundError", "".join(lines))

    def test_one_check_fails_and_the_other_finds_nothing(self):
        self.kmer_database()
        self.write("ACGT")
        found = duplicatedregions.check_duplicates(self.genome, self.runner)
        self.assertEqual(duplicatedregions.summary_warnings(found), ["duplicated regions not checked"])

    def test_one_check_fails_and_the_other_finds_a_gene_twice(self):
        self.kmer_database()
        merlin = genome("hcmv_genome.fasta")
        self.write(merlin[:19300] + merlin[16800:])
        found = duplicatedregions.check_duplicates(self.genome, self.runner)
        self.assertEqual(duplicatedregions.summary_warnings(found),
                         ["UL9 and UL11 in the genome twice: possible mixed infection"])
        self.assertIn("could not check against Merlin (blastn exited 3)\n", duplicatedregions.warning_lines(found))


class Text(unittest.TestCase):
    """What logFile.log and the batch summary get."""

    Place = duplicatedregions.Place

    def test_nothing_found_writes_nothing(self):
        found = duplicatedregions.Duplicates([], 0, [], [])
        self.assertEqual(duplicatedregions.warning_lines(found), [])
        self.assertEqual(duplicatedregions.summary_warnings(found), [])

    def test_a_region_and_three_genes(self):
        genes = [duplicatedregions.Gene(n, self.Place(100, 900, "G8", 1.0), self.Place(2100, 2900, "G6", 0.75))
                 for n in ("RL12", "RL13", "UL1")]
        found = duplicatedregions.Duplicates(
            [duplicatedregions.Region((12001, 14500), (12010, 14520), (14600, 17090))], 2500, genes, [])
        self.assertEqual(duplicatedregions.summary_warnings(found), [
            "2.5 kb in the genome twice, including RL12, RL13 and UL1: possible mixed infection"])
        self.assertEqual(duplicatedregions.warning_lines(found)[:3], [
            "WARNING! Regions in the genome twice, in the same direction (possible mixed infection):\n",
            "Merlin 12,001-14,500: at 12,010-14,520 and at 14,600-17,090 in the genome\n",
            "RL12: at 100-900 (G8) and at 2,100-2,900 (G6) in the genome\n"])


class StageSixWiring(unittest.TestCase):
    """Stage 6 checks the genome it has just delivered, beside the missing-end check. Source-level: the
    stage needs the whole toolchain. The assembly smoke runs check that no false warning is given."""

    CHECK = 'duplicatedregions.check_duplicates(batch_dir+"/"+projectName+"_genome.fasta", runner)'

    def test_the_delivered_genome_is_checked_and_reported(self):
        with open(os.path.join(REPO, "src", "scripts", "utils", "assemblypipeline.py")) as fh:
            src = fh.read()
        self.assertEqual(src.count(self.CHECK), 1)
        check = src.index(self.CHECK)
        self.assertLess(src.index("ctx.genome = batch_dir"), check)
        after = src[check:src.index("Second consensus calling ended at", check)]
        self.assertIn("ctx.warnings += duplicatedregions.summary_warnings(duplicates)", after)
        self.assertIn("logFile.write(", after)


if __name__ == "__main__":
    unittest.main()
