"""SNP calling's per-sample SNP table (utils/buildTable.py), now delivered to users (#73).

It was written from a Python set, so its rows came out in a different order each run, and its header
named 6 columns ("Sample", Gene, PosGenome, PosGene, RefCodon, AltCodon) over 7 key fields (gene,
genome position, gene position, ref/alt codon, ref/alt amino acid), so every value sat under the
wrong heading; the sample column was titled with the temp-folder path.

Runs the real script on a small _snpEffect.txt. No deps (stdlib only).
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(REPO, "src", "scripts", "snpCalling", "utils", "buildTable.py")

EFFECT = ("Position\tStrand\tRelativePosition\tFrequency\tCoverage\tRefBase\tTargetBase\tRefCodon\t"
          "TargetCodon\tRefAA\tTargetAA\n"
          "UL77\t114038\t+\t1812\t100.0\t39.0\tC\tG\tCGT\tCGG\tR\tR\n"
          "RL11\t9143\t+\t2\t87.5\t58.0\tT\tC\tATG\tACG\tM\tT\n"
          "UL46\t61085\t-\t594\t100.0\t40.0\tA\tG\tACA\tACG\tT\tT\n"
          "UL46\t61085\t-\t594\t100.0\t40.0\tA\tG\tACA\tACG\tT\tT\n"     # a repeat: one row
          "UL10\t13000\t+\t77\t12.0\t40.0\tA\tG\tAAA\tAAG\tK\tK\n")


class BuildTable(unittest.TestCase):

    def build(self, hashseed, effect=EFFECT):
        d = tempfile.mkdtemp(prefix="snptable_")
        self.addCleanup(shutil.rmtree, d)
        temp = os.path.join(d, "sampleX_4864985345_tempFolder")
        os.mkdir(temp)
        with open(os.path.join(temp, "sampleX_SNPs.vcf_snpEffect.txt"), "w") as fh:
            fh.write(effect)
        with open(os.path.join(temp, "file2Plot"), "w") as fh:
            fh.write("sampleX_4864985345_tempFolder/sampleX_SNPs.vcf_snpEffect.txt\n")
        env = dict(os.environ, PYTHONHASHSEED=str(hashseed))
        subprocess.run([sys.executable, SCRIPT, "sampleX_4864985345_tempFolder/file2Plot"], cwd=d, env=env, check=True)
        with open(os.path.join(temp, "file2Plot_snpTable.txt")) as fh:
            return fh.read()

    def test_header_names_every_column_and_the_sample(self):
        header = self.build(0).splitlines()[0].rstrip("\t").split("\t")
        self.assertEqual(header, ["Gene", "PosGenome", "PosGene", "RefCodon", "AltCodon", "RefAA", "AltAA", "sampleX"])

    def test_rows_in_genome_order_whatever_the_hash_seed(self):
        tables = {self.build(seed) for seed in (0, 1, 2, 3)}
        self.assertEqual(len(tables), 1)
        rows = [l.rstrip("\t").split("\t") for l in tables.pop().splitlines()[1:]]
        self.assertEqual(rows, [
            ["RL11", "9143", "2", "ATG", "ACG", "M", "T", "87.5"],
            ["UL10", "13000", "77", "AAA", "AAG", "K", "K", "12.0"],
            ["UL46", "61085", "594", "ACA", "ACG", "T", "T", "100.0"],
            ["UL77", "114038", "1812", "CGT", "CGG", "R", "R", "100.0"]])


    def test_a_sample_without_coding_snps_still_has_its_column(self):
        table = self.build(0, effect=EFFECT.splitlines(True)[0])
        self.assertEqual(table.splitlines(), ["\t".join(["Gene", "PosGenome", "PosGene", "RefCodon", "AltCodon",
                                                          "RefAA", "AltAA", "sampleX"]) + "\t"])


if __name__ == "__main__":
    unittest.main()
