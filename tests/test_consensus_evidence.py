"""How much evidence a consensus correction needs (#321, ADR-0012).

Stages 4 and 6 correct the genome a portion at a time (`consensusPortion`): reads aligned with bowtie2,
`samtools mpileup`, `varscan mpileup2cns`, then varscanFilter.py keeps a change only where more reads show
the new base than the current one. At low coverage that kept bases most reads contradict, for two reasons:
varscan wanted 8 reads and about 5 agreeing ones (its p-value), and mpileup left out pairs bowtie2 called
improper (over 500 bases apart, or reads that run past each other).

Now:
- a single-base change needs 2 reads for it and more for it than against (varscan `--p-value 1
  --min-coverage 2`, then varscanFilter.py's rule);
- an insertion or deletion keeps today's evidence: varscanFilter.py drops one with fewer than 8 reads of
  good quality (varscan's DP) or a p-value above 0.01, which is what varscan's defaults let through;
- the correction alignments (each portion, and the last round) use bowtie2 `-X 1000 --dovetail`.
Scaffolding's and stage 6's insert-size alignments are unchanged, and so is the last round's varscan,
which applies only insertions and deletions (`-g 1`).

- VarscanFilter: runs the real script on a written VCF; needs Biopython (it imports it).
- PortionCommands: runs consensusPortion with a runner that records each command; no tools.
- OtherAlignments: reads the pipeline's source for the alignments that must not change.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UTILS = os.path.join(REPO, "src", "scripts", "utils")
FILTER = os.path.join(REPO, "src", "scripts", "assembly", "utils", "varscanFilter.py")
PIPELINE = os.path.join(UTILS, "assemblypipeline.py")
sys.path.insert(0, UTILS)

try:
    import assemblypipeline
    _IMPORT_ERR = None
except Exception as exc:  # Biopython absent
    assemblypipeline, _IMPORT_ERR = None, exc

try:
    import Bio  # noqa: F401  (varscanFilter.py imports it)
    _HAVE_BIO = True
except ImportError:
    _HAVE_BIO = False

HEADER = ("##fileformat=VCFv4.1\n"
          "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tSample1\n")
FORMAT = "GT:GQ:SDP:DP:RD:AD:FREQ:PVAL:RBQ:ABQ:RDF:RDR:ADF:ADR"


def call(pos, ref, alt, depth, against, for_, pvalue):
    """A varscan mpileup2cns VCF line: `depth` reads of good quality (DP), `against` showing the current
    base (RD), `for_` the new one (AD)."""
    sample = "1/1:20:%d:%d:%d:%d:50%%:%s:30:30:0:0:0:0" % (depth, depth, against, for_, pvalue)
    return "\t".join(["g", str(pos), ".", ref, alt, ".", "PASS", "ADP=%d" % depth, FORMAT, sample]) + "\n"


@unittest.skipUnless(_HAVE_BIO, "varscanFilter.py needs Biopython")
class VarscanFilter(unittest.TestCase):

    def kept(self, *lines):
        work = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, work)
        with open(os.path.join(work, "in.vcf"), "w") as fh:
            fh.write(HEADER + "".join(lines))
        subprocess.run([sys.executable, FILTER, "-i", "in.vcf", "-o", "out.vcf"], cwd=work, check=True,
                       stdout=subprocess.DEVNULL)
        with open(os.path.join(work, "out.vcf")) as fh:
            return [l.split("\t")[1] for l in fh if not l.startswith("#")]

    def test_a_base_change_with_two_reads_for_and_fewer_against_is_kept(self):
        self.assertEqual(self.kept(call(100, "C", "T", 3, 1, 2, "0.33")), ["100"])

    def test_a_base_change_needs_more_reads_for_than_against(self):
        self.assertEqual(self.kept(call(100, "C", "T", 4, 2, 2, "0.25")), [])

    def test_an_insertion_or_deletion_with_that_evidence_is_dropped(self):
        self.assertEqual(self.kept(call(100, "A", "AT", 3, 1, 2, "0.33"),
                                   call(200, "AT", "A", 3, 1, 2, "0.33")), [])

    def test_an_insertion_or_deletion_needs_8_reads(self):
        self.assertEqual(self.kept(call(100, "A", "AT", 7, 0, 7, "2.0E-4"),
                                   call(200, "AT", "A", 8, 0, 8, "7.7E-5")), ["200"])

    def test_an_insertion_or_deletion_needs_a_p_value_of_at_most_0_01(self):
        self.assertEqual(self.kept(call(100, "A", "AT", 12, 4, 8, "0.012"),
                                   call(200, "ATG", "A", 12, 5, 7, "0.0049")), ["200"])

    def test_an_insertion_or_deletion_with_todays_evidence_is_kept(self):
        self.assertEqual(self.kept(call(100, "A", "ACC", 30, 2, 28, "1.2E-15"),
                                   call(200, "ACGT", "A", 20, 0, 20, "6.8E-12")), ["100", "200"])


class Recorder:
    """A command runner that records each command and writes an empty file for its stdout."""

    installation_directory = "/inst/"

    def __init__(self):
        self.commands = []

    def run(self, *argv, stdout=None):
        self.commands.append(argv)
        if stdout:
            open(stdout, "w").close()

    def find(self, *prefix):
        found = [c for c in self.commands if c[:len(prefix)] == prefix]
        assert len(found) == 1, (prefix, self.commands)
        return found[0]


@unittest.skipUnless(assemblypipeline is not None, "assemblypipeline not importable: %s" % _IMPORT_ERR)
class PortionCommands(unittest.TestCase):

    def setUp(self):
        work = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, work)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(work)
        open("output_filtered.vcf", "w").close()   # varscanFilter.py's output
        self.runner = Recorder()
        assemblypipeline.consensusPortion(self.runner, "/inst/", "4", lambda line: None,
                                          *assemblypipeline.consensus_portions(235645)[0])

    def test_the_alignment_counts_pairs_up_to_1000_apart_and_reads_that_run_past_each_other(self):
        bowtie2 = self.runner.find("bowtie2")
        self.assertEqual(bowtie2[bowtie2.index("-X") + 1], "1000")
        self.assertIn("--dovetail", bowtie2)

    def test_varscan_calls_a_base_from_2_reads(self):
        varscan = self.runner.find("varscan", "mpileup2cns")
        self.assertEqual(varscan[varscan.index("--min-coverage") + 1], "2")
        self.assertEqual(varscan[varscan.index("--p-value") + 1], "1")

    def test_the_filter_has_no_indel_validation(self):
        # Without -g it applies the evidence rules above; -g is the last round's.
        self.assertNotIn("-g", self.runner.find("python3", "/inst/src/scripts/assembly/utils/varscanFilter.py"))


def bowtiePE_calls(src):
    """Each `bowtiePE(...)` call in the pipeline (not its definition), as written."""
    return re.findall(r"(?<!def )bowtiePE\(([^\n]*)\)", src)


class OtherAlignments(unittest.TestCase):

    def setUp(self):
        with open(PIPELINE) as fh:
            self.src = fh.read()

    def test_only_the_correction_alignments_change(self):
        calls = bowtiePE_calls(self.src)
        self.assertEqual(len(calls), 4, calls)
        changed = [c for c in calls if "PILEUP_PAIRS" in c]
        self.assertEqual(len(changed), 2, calls)
        self.assertTrue(any(c.startswith("reference,") for c in changed), "each portion")
        self.assertTrue(any(c.startswith("projectName+\"_genome.fasta\"") for c in changed), "the last round")

    def test_the_last_round_aligns_like_the_portions(self):
        last = self.src[self.src.index('log("*  Last consensus calling....")'):]
        self.assertIn("PILEUP_PAIRS", bowtiePE_calls(last)[0])

    def test_the_last_round_still_calls_with_varscans_defaults_and_applies_only_indels(self):
        last = self.src[self.src.index('log("*  Last consensus calling....")'):]
        varscan = re.search(r'runner\.run\("varscan", "mpileup2cns"[^\n]*', last).group(0)
        self.assertNotIn("--min-coverage", varscan)
        self.assertNotIn("--p-value", varscan)
        self.assertIn('"-g", "1"', re.search(r'varscanFilter\.py"[^\n]*', last).group(0))


if __name__ == "__main__":
    unittest.main()
