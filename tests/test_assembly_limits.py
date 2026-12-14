"""#298: the threads and memory settings limit every assembly step that can be limited.

SPAdes ran with its own 16 threads and all the computer's memory whatever was chosen, and other steps
had fixed thread counts. SPAdes runs that failed were reported only in tools.log. The helpers run here as
the pipeline runs them, with stand-in tools that record their arguments.
"""
import glob
import os
import re
import shutil
import sys
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(TESTS)
sys.path.insert(0, TESTS)
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
import assemblyconf  # noqa: E402
import assemblylimits  # noqa: E402
import assemblypipeline  # noqa: E402
import toolrunner  # noqa: E402
from test_assembly_helpers_fail_loudly import HelperTestCase, READS50  # noqa: E402
from test_assemblypipeline import BatchFolder  # noqa: E402
from test_toolrunner import FakeInstall  # noqa: E402

UTILS = os.path.join(REPO, "src", "scripts", "assembly", "utils")

# What SPAdes 4.2 printed when 8 threads' buffers didn't fit in 1 GB (2026-12-13). It goes to stdout and
# spades.log, not stderr.
OUT_OF_MEMORY = ("mimalloc: error: unable to allocate OS memory (62914560 bytes, error code: 12 "
                 "[Cannot allocate memory], address: (nil), large only: 0, allow large: 1)")
# The lines every run has, which mustn't be taken for running out.
NORMAL_LOG = "  Memory limit (in Gb): 4\n  Memory limit set to 4 Gb\n"

# Stand-in SPAdes: `python spades.py ... -o OUTDIR`. Records its arguments. Writes scaffolds unless the
# subsample size in OUTDIR is in $MEMORY_SIZES or $BROKEN_SIZES; "all" is every size.
SPADES = r'''
echo "$@" >> %s
out=""; prev=""
for a in "$@"; do [ "$prev" = "-o" ] && out="$a"; prev="$a"; done
size=$(echo "$out" | sed -E 's/.*outputSpades_([0-9]+)_.*/\1/')
mkdir -p "$out"; printf '%s' > "$out/spades.log"
case " $MEMORY_SIZES " in *" $size "*|*" all "*) echo '%s' >> "$out/spades.log"; exit 250;; esac
case " $BROKEN_SIZES " in *" $size "*|*" all "*) echo "a bug" >> "$out/spades.log"; exit 21;; esac
printf ">NODE_1\nACGTNNACGT\n>NODE_2\nACG\n" > "$out/scaffolds.fasta"
'''


def after(args, flag):
    return args[args.index(flag) + 1]


class TheLimits(unittest.TestCase):

    def test_spades_gets_the_threads_and_the_memory(self):
        self.assertEqual(assemblylimits.spades_args(8, 16), ["-t", "8", "-m", "16"])

    def test_spades_gets_at_most_4_threads_per_gb(self):
        # more threads' buffers don't fit, and SPAdes fails at once
        self.assertEqual(assemblylimits.spades_args(24, 4), ["-t", "16", "-m", "4"])
        self.assertEqual(assemblylimits.spades_args("16", "4"), ["-t", "16", "-m", "4"])

    def test_read_normalisation_reserves_at_most_4_gb(self):
        self.assertEqual([assemblylimits.normalisation_memory(gb) for gb in (4, 8, 32)], ["4e9"] * 3)


class NoFixedThreadCount(unittest.TestCase):

    def test_no_assembly_step_has_its_own(self):
        fixed = re.compile(r"""["'](-t|-T|-p|-@|--threads|-num_threads|-threads)["'],\s*["']?\d""")
        paths = glob.glob(os.path.join(UTILS, "*.py")) + [
            os.path.join(REPO, "src", "scripts", "utils", n + ".py") for n in
            ("assemblypipeline", "assemblylimits", "alignment", "bamfastq", "lowcoverage", "genomeends",
             "duplicatedregions", "endrebuild")]
        found = []
        for path in paths:
            with open(path) as fh:
                found += ["%s:%d" % (os.path.basename(path), n) for n, line in enumerate(fh, 1)
                          if fixed.search(line.split("#")[0])]
        self.assertEqual(found, [])


class SpadesCase(HelperTestCase):

    def setUp(self):
        super().setUp()
        self.calls = os.path.join(self.work, "calls.txt")
        self.tool(toolrunner.TOOLS["seqtk"][0], "seqtk", 'cat "$3"')
        self.tool("condaSpades", "python", SPADES % (self.calls, NORMAL_LOG.replace("\n", "\\n"), OUT_OF_MEMORY))
        self.tool("condaSpades", "spades.py", "")
        self.fail_at()

    def fail_at(self, memory="", broken=""):
        for name, value in (("MEMORY_SIZES", memory), ("BROKEN_SIZES", broken)):
            os.environ[name] = value
            self.addCleanup(os.environ.pop, name, None)


class Stage2(SpadesCase):
    """getBestAssembly.py: ten SPAdes runs, on 5, 15, 25, 35 and 45 read pairs, twice."""

    def best(self, threads="6", memory="4"):
        r1 = self.write("s_1.fastq", READS50)
        r2 = self.write("s_2.fastq", READS50.replace("/1", "/2"))
        return self.helper("getBestAssembly.py", r1, r2, "stats.txt", self.inst + "/", threads, memory)

    def failures(self):
        here = os.getcwd()
        os.chdir(self.work)
        try:
            return assemblylimits.read_spades_failures()
        finally:
            os.chdir(here)

    def test_every_run_gets_the_limits(self):
        proc = self.best(threads="6", memory="4")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        with open(self.calls) as fh:
            calls = [line.split() for line in fh]
        self.assertEqual(len(calls), 10)
        self.assertEqual({(after(c, "-t"), after(c, "-m")) for c in calls}, {("6", "4")})

    def test_no_failures_are_reported_when_all_runs_work(self):
        self.best()
        self.assertEqual(self.failures(), (10, []))

    def test_the_runs_that_fail_are_listed_with_why(self):
        self.fail_at(memory="45", broken="5")
        proc = self.best()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        runs, failed = self.failures()
        self.assertEqual(runs, 10)
        self.assertEqual(failed, [assemblylimits.SpadesFailure(5, 1, "exit 21"),
                                  assemblylimits.SpadesFailure(45, 1, assemblylimits.OUT_OF_MEMORY),
                                  assemblylimits.SpadesFailure(5, 2, "exit 21"),
                                  assemblylimits.SpadesFailure(45, 2, assemblylimits.OUT_OF_MEMORY)])

    def test_when_all_run_out_of_memory_the_failure_says_so(self):
        self.fail_at(memory="all")
        proc = self.best()
        self.assertNotEqual(proc.returncode, 0)
        last = proc.stderr.strip().splitlines()[-2:]   # FAILED shows the end of it
        self.assertIn("SPAdes produced no assembly", last[0])
        self.assertIn("ran out of memory at the limit of 4 GB", last[1])

    def test_when_all_fail_otherwise_memory_is_not_named(self):
        self.fail_at(broken="all")
        proc = self.best()
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("out of memory", proc.stderr)


class Stage3(SpadesCase):
    """createCenterScaffold.py, up to its SPAdes run."""

    def setUp(self):
        super().setUp()
        env = lambda name: toolrunner.TOOLS[name][0]  # noqa: E731
        self.tool(env("bowtie2-build"), "python", "exit 0")
        self.tool(env("bowtie2"), "bowtie2", "exit 0")
        self.tool(env("samtools"), "samtools", "exit 0")
        self.tool("condaLegacy", "nucmer", 'echo "stand-in nucmer: stop here" >&2; exit 1')

    def scaffold(self):
        return self.helper("createCenterScaffold.py", "s1", self.inst + "/", "450", "16", "8")

    def test_spades_gets_the_limits(self):
        self.scaffold()
        with open(self.calls) as fh:
            call = fh.read().split()
        self.assertEqual((after(call, "-t"), after(call, "-m")), ("16", "8"))

    def test_running_out_of_memory_is_named(self):
        self.fail_at(memory="all")
        proc = self.scaffold()
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("ran out of memory at the limit of 8 GB", proc.stderr.strip().splitlines()[-1])

    def test_another_failure_is_not_blamed_on_memory(self):
        self.fail_at(broken="all")
        proc = self.scaffold()
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("spades.py failed (exit 21)", proc.stderr)
        self.assertNotIn("out of memory", proc.stderr)


class Stage6(HelperTestCase):

    def test_jellyfish_gets_the_threads_and_starts_small(self):
        calls = os.path.join(self.work, "calls.txt")
        self.tool(toolrunner.TOOLS["jellyfish"][0], "jellyfish", 'echo "$@" >> %s' % calls)
        vcf = self.write("output.vcf", "##x\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS\n")
        ref = self.write("genome.fasta", ">g\nACGTACGTACGT\n")
        proc = self.helper("varscanFilter.py", "-i", vcf, "-o", "out.vcf", "-g", "1", "-1", "r_1.fq", "-2", "r_2.fq",
                           "-r", ref, "-p", self.inst + "/", "-t", "3")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        with open(calls) as fh:
            call = fh.read().split()
        self.assertEqual((call[0], after(call, "-t"), after(call, "-s")), ("count", "3", "10M"))


class WhatTheSummarySays(unittest.TestCase):
    F = assemblylimits.SpadesFailure

    def test_nothing_failed(self):
        self.assertIsNone(assemblylimits.spades_warning(10, []))
        self.assertEqual(assemblylimits.spades_log_lines(10, [], 8), [])

    def test_all_the_failures_for_memory(self):
        failed = [self.F(5, 1, assemblylimits.OUT_OF_MEMORY)] * 3
        self.assertEqual(assemblylimits.spades_warning(10, failed), "3 of 10 SPAdes runs failed (out of memory)")

    def test_none_for_memory(self):
        self.assertEqual(assemblylimits.spades_warning(10, [self.F(5, 1, "exit 21")]), "1 of 10 SPAdes runs failed")

    def test_some_for_memory(self):
        failed = [self.F(5, 1, "exit 21"), self.F(45, 1, assemblylimits.OUT_OF_MEMORY)]
        self.assertEqual(assemblylimits.spades_warning(10, failed), "2 of 10 SPAdes runs failed (1 out of memory)")

    def test_the_log_lists_each_and_says_what_to_do(self):
        failed = [self.F(9000, 1, "exit 21"), self.F(81000, 2, assemblylimits.OUT_OF_MEMORY)]
        self.assertEqual(assemblylimits.spades_log_lines(10, failed, 4), [
            "WARNING! 2 of 10 SPAdes runs failed (1 out of memory); the genome is made from the best of the others.\n",
            "- 9,000 read pairs, pass 1: exit 21\n",
            "- 81,000 read pairs, pass 2: out of memory\n",
            "SPAdes ran out of memory at the limit of 4 GB. Raise the memory limit and run the sample again.\n"])

    def test_without_a_memory_failure_the_log_doesnt_mention_the_limit(self):
        lines = assemblylimits.spades_log_lines(10, [self.F(9000, 1, "exit 21")], 4)
        self.assertNotIn("memory", "".join(lines))


class TheFailuresReachTheSample(BatchFolder):
    """Stage 2 through the pipeline, with a stand-in getBestAssembly.py and the later stages left out."""

    def setUp(self):
        super().setUp()
        self.inst = FakeInstall()
        self.addCleanup(self.inst.cleanup)
        self.inst.tool("condaApp", "python", 'exec %s "$@"' % sys.executable)
        for stage in ("_scaffold", "_first_consensus", "_refine_assembly", "_final_consensus"):
            self.addCleanup(setattr, assemblypipeline, stage, getattr(assemblypipeline, stage))
            setattr(assemblypipeline, stage, lambda s: None)

    def stage2(self, failures, **settings):
        for name in ("interleave-reads.py", "normalize-by-median.py"):
            self.inst.tool(toolrunner.TOOLS[name][0], name, "exit 0")
        folder = os.path.join(self.inst.root, "src", "scripts", "assembly", "utils")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "splitIntervealed.py"), "w") as fh:
            fh.write("open('newRead_1.fastq','w'); open('newRead_2.fastq','w')\n")
        with open(os.path.join(folder, "getBestAssembly.py"), "w") as fh:
            fh.write("import sys; sys.path.insert(0, %r); import assemblylimits as a\n"
                     "open('args.txt','w').write(' '.join(sys.argv[1:]))\n"
                     "a.write_spades_failures(10, [a.SpadesFailure(*f) for f in %r])\n"
                     "open('scaffolds.fasta','w'); open('assemblyStatistics.txt','w')\n"
                     % (os.path.join(REPO, "src", "scripts", "utils"), failures))
        configs = assemblyconf.load_all([self.conf("s", Reads_quality_filter="no")])
        [result] = assemblypipeline.assemble_batch(
            configs, self.settings(installation_directory=self.inst.dir, **settings), log=self.lines.append)
        self.assertTrue(result.ok, result.reason)
        folder = os.path.join(self.batch_dir, "s")
        with open(os.path.join(folder, "logFile.log")) as fh:
            return result, fh.read(), folder

    def test_the_settings_reach_the_script(self):
        _, _, folder = self.stage2([], threads=7, memory_gb=16)
        with open(os.path.join(folder, "args.txt")) as fh:
            self.assertEqual(fh.read().split()[-2:], ["7", "16"])

    def test_failed_runs_are_in_the_summary_and_the_log(self):
        result, log, folder = self.stage2([(81000, 2, assemblylimits.OUT_OF_MEMORY)], memory_gb=4)
        self.assertEqual(result.warnings, ["1 of 10 SPAdes runs failed (out of memory)"])   # the summary's
        self.assertIn("\nWARNING! 1 of 10 SPAdes runs failed (out of memory)", log)
        self.assertFalse(os.path.exists(os.path.join(folder, assemblylimits.FAILURES_FILE)))

    def test_no_failed_run_no_warning(self):
        result, log, _ = self.stage2([])
        self.assertEqual(result.warnings, [])
        self.assertNotIn("WARNING!", log)


if __name__ == "__main__":
    unittest.main()
