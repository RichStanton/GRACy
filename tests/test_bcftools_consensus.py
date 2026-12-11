"""`bcftools consensus` is given its reference with `-f`, never on stdin, and `-s -` (#197).

GRACy used to feed the reference FASTA on stdin with no `-f`; bcftools' manual never says that
works, and only one example relies on it. Both sites (assembly's portion helper for stages 4 and 6,
and its final consensus) name the reference explicitly, so a bcftools upgrade can't silently stop
reading it.

The overlap probe runs hand-written variants that overlap each other through the installed
bcftools (whichever env the runner names) and holds bcftools 1.25's output. bcftools 1.11 gives the
same sequences, skips the same sites and applies the same count (#197's PR); only its opening
"Note:" line is worded differently, and nothing reads it.

`-s -` ("ignore samples and use REF,ALT") keeps bcftools 1.11's behaviour on varscan's VCF, which
carries a sample column: given no sample, 1.11 applied every record's ALT whatever its genotype,
while 1.25 reads the first sample's FORMAT/GT and writes an IUPAC code for each heterozygous call.
An IUPAC base in the assembly then stops lastz in stage 6 (assembly --variant-reads, #197's bar).
"""

import os
import re
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "src")
sys.path.insert(0, os.path.join(SRC, "scripts", "utils"))
import toolrunner  # noqa: E402


def _bin(tool):
    env, *argv = toolrunner.TOOLS[tool]
    return os.path.join(SRC, env, "bin", argv[-1])


BCFTOOLS, BGZIP, TABIX = _bin("bcftools"), _bin("bgzip"), _bin("tabix")

# contig: (reference, [(pos, REF, ALT)], expected consensus)
PROBE = {
    "del_snp": ("TTTTACGTACGTTTTTTTTT", [(5, "ACGTA", "A"), (7, "G", "C")], "TTTTACGTTTTTTTTT"),
    "del_ref": ("TTTTACGTACGTTTTTTTTT", [(5, "ACG", "A"), (7, "GTA", "G")], "TTTTACGTTTTTTTTT"),
    "ins_snp": ("TTTTTTTTTCAGTTTTTTTT", [(10, "C", "CTT"), (11, "A", "G")], "TTTTTTTTTCTTGGTTTTTTTT"),
    "two_snps": ("TTTTTTTTTAGGTTTTTTTT", [(10, "A", "G"), (10, "A", "C")], "TTTTTTTTTGGGTTTTTTTT"),
    "del_del": ("TTTTACGTACGTTTTTTTTT", [(5, "ACGT", "A"), (6, "CGTAC", "C")], "TTTTAACGTTTTTTTTT"),
    "del_in_del": ("TTTTACGTACGTTTTTTTTT", [(5, "ACGTAC", "A"), (7, "GT", "G")], "TTTTAGTTTTTTTTT"),
    "snp_then_del": ("TTTTACGTACGTTTTTTTTT", [(5, "A", "G"), (5, "ACGT", "A")], "TTTTGACGTTTTTTTTT"),
}
SKIPPED = ["del_snp:7", "two_snps:10", "del_del:6", "del_in_del:7"]


def consensus_calls():
    """[(relative path, call text)] for every runner.run("bcftools", "consensus", ...) under src/."""
    calls = []
    for root, dirs, files in os.walk(SRC):
        dirs[:] = [d for d in dirs if not d.startswith("conda") and d != "miniforge"]
        for name in files:
            if name.endswith(".py"):
                path = os.path.join(root, name)
                with open(path, errors="replace") as fh:
                    text = fh.read()
                for m in re.finditer(r'runner\.run\("bcftools",\s*"consensus"[^\n]*', text):
                    calls.append((os.path.relpath(path, REPO), m.group(0)))
    return calls


class ConsensusNamesItsReference(unittest.TestCase):

    def test_there_are_exactly_two_sites(self):
        calls = consensus_calls()
        self.assertEqual(len(calls), 2, calls)
        self.assertEqual({path for path, _ in calls}, {os.path.join("src", "scripts", "utils", "assemblypipeline.py")})

    def test_each_passes_f_and_nothing_on_stdin(self):
        for _path, call in consensus_calls():
            with self.subTest(call=call):
                self.assertRegex(call, r'"-f",\s*\w')
                self.assertNotIn("stdin=", call)

    def test_each_ignores_genotypes_with_s_dash(self):
        for _path, call in consensus_calls():
            with self.subTest(call=call):
                self.assertRegex(call, r'"-s",\s*"-"')


@unittest.skipUnless(all(os.path.exists(b) for b in (BCFTOOLS, BGZIP, TABIX)), "bcftools, bgzip or tabix not installed (%s)" % os.path.dirname(BCFTOOLS))
class HeterozygousCallTakesItsAlt(unittest.TestCase):
    """A varscan-shaped VCF (one sample, GT 0/1 and 1/1) with `-s -` gets each ALT, never an IUPAC code."""

    def test_alt_applied_whatever_the_genotype(self):
        work = tempfile.mkdtemp()
        self.addCleanup(subprocess.run, ["rm", "-rf", work])
        ref, vcf = os.path.join(work, "ref.fa"), os.path.join(work, "het.vcf")
        with open(ref, "w") as fh:
            fh.write(">c\nTTTTCTTTTTATTTTTTTTT\n")
        with open(vcf, "w") as fh:
            fh.write("##fileformat=VCFv4.2\n##contig=<ID=c,length=20>\n"
                     '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">\n'
                     "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tSample1\n"
                     "c\t5\t.\tC\tG\t.\tPASS\t.\tGT\t0/1\n"
                     "c\t11\t.\tA\tT\t.\tPASS\t.\tGT\t1/1\n")
        with open(vcf + ".gz", "wb") as out:
            subprocess.run([BGZIP, "-c", vcf], stdout=out, check=True)
        subprocess.run([TABIX, "-f", vcf + ".gz"], check=True)
        proc = subprocess.run([BCFTOOLS, "consensus", "-s", "-", "-f", ref, vcf + ".gz"], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.split()[1], "TTTTGTTTTTTTTTTTTTTT")



@unittest.skipUnless(all(os.path.exists(b) for b in (BCFTOOLS, BGZIP, TABIX)), "bcftools, bgzip or tabix not installed (%s)" % os.path.dirname(BCFTOOLS))
class OverlapProbe(unittest.TestCase):
    """A deletion with a SNP inside it, a REF overlapping a deletion's end, a SNP right after an
    insertion, two SNPs at one position, a deletion starting or lying inside a deletion, and a SNP
    and a deletion at one position."""

    def setUp(self):
        self.work = tempfile.mkdtemp()
        self.addCleanup(subprocess.run, ["rm", "-rf", self.work])
        ref = os.path.join(self.work, "ref.fa")
        with open(ref, "w") as fh:
            for contig, (seq, _, _) in PROBE.items():
                fh.write(">%s\n%s\n" % (contig, seq))
        vcf = os.path.join(self.work, "probe.vcf")
        with open(vcf, "w") as fh:
            fh.write("##fileformat=VCFv4.2\n")
            for contig, (seq, _, _) in PROBE.items():
                fh.write("##contig=<ID=%s,length=%d>\n" % (contig, len(seq)))
            fh.write("#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n")
            for contig, (_, rows, _) in PROBE.items():
                for pos, r, a in rows:
                    fh.write("%s\t%d\t.\t%s\t%s\t.\tPASS\t.\n" % (contig, pos, r, a))
        with open(vcf + ".gz", "wb") as out:
            subprocess.run([BGZIP, "-c", vcf], stdout=out, check=True)
        subprocess.run([TABIX, "-f", vcf + ".gz"], check=True)
        self.proc = subprocess.run([BCFTOOLS, "consensus", "-f", ref, vcf + ".gz"], stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, universal_newlines=True)

    def test_each_case_gives_the_held_sequence(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stderr)
        lines = self.proc.stdout.split()
        got = dict(zip((l[1:] for l in lines[0::2]), lines[1::2]))
        for contig, (_, _, expected) in PROBE.items():
            with self.subTest(contig=contig):
                self.assertEqual(got[contig], expected)

    def test_the_same_sites_are_skipped_and_the_rest_applied(self):
        skipped = re.findall(r"The site (\S+) overlaps with another variant, skipping", self.proc.stderr)
        self.assertEqual(skipped, SKIPPED)
        self.assertIn("Applied 10 variants", self.proc.stderr)


if __name__ == "__main__":
    unittest.main()
