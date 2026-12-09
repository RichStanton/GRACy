"""One paired-end alignment chain for five sites (#13): src/scripts/utils/alignment.py.

bowtie2 -> `samtools view -bS -h` -> `samtools sort` was copied at five sites and the copies drifted
(#82: SNP calling's lacked an index). The helper runs the same commands each site ran, so behaviour
is unchanged. The one difference: bowtie2's options come in one fixed order (extra args, -1 -2 -x -S,
then -p), which at reads filtering and gap prediction changes only the command line recorded in an
intermediate SAM's @PG header.

Real processes, no mocks: fake tools in a throwaway install record their arguments.
"""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_toolrunner import RunnerTestCase, toolrunner, REPO  # noqa: E402

sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
import alignment  # noqa: E402

# The real entries, so the stubs follow a tool when an env step moves it (#193-#200).
TOOLS = {name: toolrunner.TOOLS[name] for name in ("bowtie2", "samtools", "bowtie2-build")}
ENV = {name: spec[0] for name, spec in TOOLS.items()}


class AlignmentTestCase(RunnerTestCase):

    def setUp(self):
        super().setUp()
        self.calls = os.path.join(self.work, "calls.txt")
        record = 'echo "%s $*" >> ' + self.calls
        self.inst.tool(ENV["bowtie2"], "bowtie2", record % "bowtie2")
        # `view` writes the BAM to stdout; `sort -o OUT IN` writes OUT
        self.inst.tool(ENV["samtools"], "samtools", (record % "samtools") + '\n[ "$1" = view ] && echo BAM\n'
                       '[ "$1" = sort ] && echo SORTED > "$3"\nexit 0')
        self.inst.tool(ENV["bowtie2-build"], "python", record % "python")   # runs bowtie2-build
        self.cwd = os.getcwd()
        os.chdir(self.work)
        self.addCleanup(os.chdir, self.cwd)
        self.runner = toolrunner.ToolRunner(self.inst.dir, tools=TOOLS)

    def recorded(self):
        with open(self.calls) as fh:
            return [l.split() for l in fh.read().splitlines()]


class SiteCommands(AlignmentTestCase):
    """Each site's commands, as it ran them before #13 (option order noted where it changed)."""

    def test_assembly_bowtiePE(self):
        alignment.bowtie2_index(self.runner, self.inst.dir, "ref.fasta", "reference", quiet=True)
        out = alignment.align_pe(self.runner, "reference", "r1.fq", "r2.fq", "test", threads="4")
        self.assertEqual(out, "test_sorted.bam")
        self.assertEqual(self.recorded(), [
            # -q before the positionals: the wrapper sizes the index from the second-to-last argument (#195)
            ["python", self.inst.dir + "src/%s/bin/bowtie2-build" % ENV["bowtie2-build"], "-q", "ref.fasta", "reference"],
            ["bowtie2", "-1", "r1.fq", "-2", "r2.fq", "-x", "reference", "-S", "test.sam", "-p", "4"],
            ["samtools", "view", "-bS", "-h", "test.sam"],
            ["samtools", "sort", "-o", "test_sorted.bam", "test.bam"]])
        with open("test.bam") as fh:
            self.assertEqual(fh.read(), "BAM\n")       # view's stdout went to the BAM

    def test_snp_calling(self):
        os.makedirs("T")
        alignment.align_pe(self.runner, "T/reference", "T/s_1.fastq", "T/s_2.fastq", "T/s_alignment",
                           threads="4", bowtie2_args=["--end-to-end"])
        self.assertEqual(self.recorded()[0], ["bowtie2", "--end-to-end", "-1", "T/s_1.fastq", "-2", "T/s_2.fastq",
                                              "-x", "T/reference", "-S", "T/s_alignment.sam", "-p", "4"])

    def test_genotyping_passes_no_threads(self):
        alignment.align_pe(self.runner, "hcmvReference", "d1.fq", "d2.fq", "alignmenthsbfy43223")
        self.assertEqual(self.recorded()[0], ["bowtie2", "-1", "d1.fq", "-2", "d2.fq", "-x", "hcmvReference",
                                              "-S", "alignmenthsbfy43223.sam"])

    def test_gap_prediction(self):
        alignment.bowtie2_index(self.runner, self.inst.dir, "foundSequences.fasta", "found")
        alignment.align_pe(self.runner, "found", "r1", "r2", "alignment", bowtie2_args=["--local"], view_args=["-F", "4"])
        self.assertEqual(self.recorded(), [
            ["python", self.inst.dir + "src/%s/bin/bowtie2-build" % ENV["bowtie2-build"], "foundSequences.fasta", "found"],
            # was: bowtie2 --local -x found -1 r1 -2 r2 -S alignment.sam (same options, reordered)
            ["bowtie2", "--local", "-1", "r1", "-2", "r2", "-x", "found", "-S", "alignment.sam"],
            ["samtools", "view", "-bS", "-h", "-F", "4", "alignment.sam"],
            ["samtools", "sort", "-o", "alignment_sorted.bam", "alignment.bam"]])

    def test_reads_filtering(self):
        alignment.align_pe(self.runner, "merlin/hcmv", "a_1.fq", "a_2.fq", "alignment_140875", threads="4")
        # was: ... -x merlin/hcmv -p 4 -S alignment_140875.sam (same options, reordered)
        self.assertEqual(self.recorded()[0], ["bowtie2", "-1", "a_1.fq", "-2", "a_2.fq", "-x", "merlin/hcmv",
                                              "-S", "alignment_140875.sam", "-p", "4"])


class ProgressAndFailure(AlignmentTestCase):

    def test_progress_before_view_and_sort_and_after(self):
        seen = []

        def progress(step):
            seen.append((step, len(self.recorded())))   # how many tools had run when it was called
        alignment.align_pe(self.runner, "ref", "r1", "r2", "x", progress=progress)
        self.assertEqual(seen, [("view", 1), ("sort", 2), ("done", 3)])

    def test_failed_bowtie2_stops_the_chain(self):
        self.inst.tool(ENV["bowtie2"], "bowtie2", 'echo "bowtie2 $*" >> %s; echo "index missing" >&2; exit 1' % self.calls)
        with self.assertRaises(toolrunner.ToolError) as cm:
            alignment.align_pe(self.runner, "ref", "r1", "r2", "x")
        self.assertEqual(cm.exception.tool, "bowtie2")
        self.assertEqual([c[0] for c in self.recorded()], ["bowtie2"])


# site: (bowtie2 calls left, samtools sort calls left)
SITES = {
    "utils/assemblypipeline.py": (0, 1),           # bwaPE() keeps its own chain (out of scope); #14
    "utils/snpcallingpipeline.py": (0, 0),   # moved from the window (#135)
    "utils/genotypingpipeline.py": (0, 0),   # moved from the window (#134)
    "assembly/utils/gapPrediction.py": (0, 0),
    "utils/readsfilteringpipeline.py": (1, 0),  # host removal stays (--local, unmapped reads only); #133
}


class SourceGuard(unittest.TestCase):

    def code(self, rel):
        with open(os.path.join(REPO, "src", "scripts", rel)) as fh:
            return "\n".join(l for l in fh.read().splitlines() if not l.lstrip().startswith("#"))

    def test_sites_use_the_helper(self):
        for rel, (bowtie2_left, sort_left) in SITES.items():
            with self.subTest(site=rel):
                src = self.code(rel)
                self.assertEqual(len(re.findall(r'runner\.run\("bowtie2"', src)), bowtie2_left)
                self.assertTrue("align_pe(" in src, "%s doesn't call align_pe" % rel)
                self.assertEqual(len(re.findall(r'runner\.run\("samtools", "sort"', src)), sort_left)

    def test_index_builds_through_the_helper_where_the_chain_builds(self):
        for rel in ("utils/assemblypipeline.py", "utils/snpcallingpipeline.py", "assembly/utils/gapPrediction.py"):
            with self.subTest(site=rel):
                src = self.code(rel)
                self.assertTrue("bowtie2_index(" in src, "%s doesn't call bowtie2_index" % rel)
                self.assertFalse("bowtie2-build" in src, "%s still runs bowtie2-build itself" % rel)


if __name__ == "__main__":
    unittest.main()
