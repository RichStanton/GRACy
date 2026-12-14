"""The headless assembly pipeline (src/scripts/utils/assemblypipeline.py), #14 / ADR-0007.

These run without Qt and without the toolchain, so they run in CI: a sample whose reads fail the
input check (#86) fails before any tool runs, which is enough to drive the batch end to end.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UTILS = os.path.join(REPO, "src", "scripts", "utils")
sys.path.insert(0, UTILS)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # test_toolrunner

import assemblyconf  # noqa: E402
import assemblypipeline  # noqa: E402
import batch  # noqa: E402
from test_toolrunner import FakeInstall, toolrunner  # noqa: E402

TEMPLATE = os.path.join(REPO, "tests", "fixtures", "smoke_assembly.conf.template")
GOOD_RECORD = "@r1/1\nACGT\n+\nIIII\n"
CUT_RECORD = "@r1/1\nACGT\n"   # cut off after the sequence line: fails the input check


class BatchFolder(unittest.TestCase):
    """A batch folder holding confs whose reads are written into it."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.batch_dir = os.path.join(self.dir, "batch")
        os.mkdir(self.batch_dir)
        self.lines = []
        self.prev_cwd = os.getcwd()
        self.addCleanup(os.chdir, self.prev_cwd)
        # The pipeline puts the installation's tool folders on PATH (#33); undo that afterwards.
        self.addCleanup(os.environ.__setitem__, "PATH", os.environ.get("PATH", ""))

    def conf(self, project, read1_text=GOOD_RECORD, **switches):
        """Write a conf for `project` whose first read file holds `read1_text`; `switches` replace
        the template's values by conf key (e.g. Reads_quality_filter="no")."""
        reads = os.path.join(self.dir, project + "_reads")
        os.mkdir(reads)
        names = ("merlin_1.fastq", "merlin_2.fastq", "merlinVar_1.fastq", "merlinVar_2.fastq")
        for name in names:
            with open(os.path.join(reads, name), "w") as fh:
                fh.write(read1_text if name == "merlin_1.fastq" else GOOD_RECORD)
        with open(TEMPLATE) as fh:
            text = fh.read().replace("@READS@", reads)
        switches["Project_name"] = project
        text = "".join("%s\t%s\n" % (l.split("\t")[0], switches[l.split("\t")[0]])
                       if l.split("\t")[0] in switches else l for l in text.splitlines(True))
        path = os.path.join(self.batch_dir, project + ".conf")
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def settings(self, **overrides):
        values = dict(threads=4, memory_gb=8, keep_intermediate=False,
                      installation_directory=REPO + "/", batch_dir=self.batch_dir)
        values.update(overrides)
        return assemblypipeline.RunSettings(**values)

    def run_batch(self, *paths):
        return assemblypipeline.assemble_batch(assemblyconf.load_all(list(paths)), self.settings(),
                                               log=self.lines.append)


class NoWindowNeeded(unittest.TestCase):

    def test_importing_the_pipeline_loads_no_qt(self):
        # A fresh interpreter: this test process may have loaded PyQt5 for other tests.
        code = ("import sys; sys.path.insert(0, %r); import assemblypipeline; "
                "print(sorted(m for m in sys.modules if m.startswith('PyQt')))" % UTILS)
        out = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "[]")


class ASampleThatFailsTheInputCheck(BatchFolder):

    def test_fails_in_its_own_folder_and_the_batch_reports_it(self):
        results = self.run_batch(self.conf("cut", CUT_RECORD))

        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertFalse(result.ok)
        self.assertEqual(result.name, "cut")
        self.assertEqual(result.stage, "input check")
        self.assertEqual(result.marker, os.path.join(self.batch_dir, "cut", batch.MARKER_NAME))
        self.assertTrue(os.path.isfile(result.marker))
        self.assertTrue(os.path.isfile(os.path.join(self.batch_dir, batch.SUMMARY_NAME)))
        self.assertTrue(any("cut FAILED in stage input check" in l for l in self.lines), self.lines)

    def test_the_callers_working_directory_is_given_back(self):
        os.chdir(self.dir)
        self.run_batch(self.conf("cut", CUT_RECORD))
        self.assertEqual(os.getcwd(), self.dir)


    def test_the_batch_carries_on_to_the_next_sample(self):
        results = self.run_batch(self.conf("first", CUT_RECORD), self.conf("second", CUT_RECORD))
        self.assertEqual([(r.name, r.ok) for r in results], [("first", False), ("second", False)])
        with open(os.path.join(self.batch_dir, batch.SUMMARY_NAME)) as fh:
            summary = fh.read()
        self.assertIn("0 of 2 samples completed", summary)
        self.assertIn("first:", summary)
        self.assertIn("second:", summary)

    def test_each_sample_is_announced_as_it_starts(self):
        started = []
        configs = assemblyconf.load_all([self.conf("first", CUT_RECORD), self.conf("second", CUT_RECORD)])
        assemblypipeline.assemble_batch(configs, self.settings(), log=self.lines.append,
                                        on_sample=lambda c: started.append(c.project_name))
        self.assertEqual(started, ["first", "second"])


class AFolderTheToolsCantHandle(BatchFolder):
    """#284: SPAdes and BLAST work from the batch folder's real path, so an awkward one is refused."""

    def test_nothing_runs_and_nothing_is_written(self):
        self.batch_dir = os.path.join(self.dir, "Smith & Jones")
        os.mkdir(self.batch_dir)
        conf = self.conf("cut", CUT_RECORD)
        with self.assertRaises(ValueError) as cm:
            self.run_batch(conf)
        self.assertIn('contains a space and "&"', str(cm.exception))
        self.assertEqual(os.listdir(self.batch_dir), ["cut.conf"])
        self.assertEqual(self.lines, [])


class OneSample(BatchFolder):

    def test_a_failing_sample_raises_and_gives_the_working_directory_back(self):
        config = assemblyconf.load(self.conf("cut", CUT_RECORD))
        os.chdir(self.dir)
        with self.assertRaises(ValueError) as cm:
            assemblypipeline.assemble_sample(config, self.settings(), log=self.lines.append)
        self.assertIn("record 1 is incomplete", str(cm.exception))
        self.assertEqual(os.getcwd(), self.dir)



class AssembleOne(BatchFolder):
    """#234: assemble_one runs one sample as the batch does, returning its SampleResult, so the
    one-command runner records each sample as the window does (marker, stage, warnings, genome)."""

    def test_a_failed_sample_gets_its_marker_and_stage(self):
        config = assemblyconf.load(self.conf("cut", CUT_RECORD))
        os.chdir(self.dir)
        result = assemblypipeline.assemble_one(config, self.settings(), log=self.lines.append)
        self.assertEqual((result.name, result.ok, result.stage), ("cut", False, "input check"))
        self.assertEqual(result.marker, os.path.join(self.batch_dir, "cut", batch.MARKER_NAME))
        self.assertTrue(os.path.isfile(result.marker))
        self.assertTrue(any("cut FAILED in stage input check" in l for l in self.lines), self.lines)
        self.assertEqual(os.getcwd(), self.dir)

    def test_a_completed_sample_keeps_its_warnings_and_genome(self):
        def completed(config, settings, log, ctx):
            ctx.name = config.project_name
            ctx.sample_dir = settings.batch_dir
            ctx.warnings.append("1 gap left open")
            ctx.genome = os.path.join(settings.batch_dir, "g_genome.fasta")
        real = assemblypipeline._run_sample
        assemblypipeline._run_sample = completed
        self.addCleanup(setattr, assemblypipeline, "_run_sample", real)
        result = assemblypipeline.assemble_one(assemblyconf.load(self.conf("g")), self.settings())
        self.assertEqual((result.name, result.ok, result.warnings, result.genome),
                         ("g", True, ["1 gap left open"], os.path.join(self.batch_dir, "g_genome.fasta")))

    def test_the_batch_runs_each_sample_through_it(self):
        seen = []
        real = assemblypipeline.assemble_one

        def spy(config, settings, log=print):
            seen.append(config.project_name)
            return real(config, settings, log)
        assemblypipeline.assemble_one = spy
        self.addCleanup(setattr, assemblypipeline, "assemble_one", real)
        self.run_batch(self.conf("first", CUT_RECORD), self.conf("second", CUT_RECORD))
        self.assertEqual(seen, ["first", "second"])

class RunSettingsReachTheTools(BatchFolder):
    """With a fake installation whose tools record their arguments and then fail."""

    def setUp(self):
        super().setUp()
        self.inst = FakeInstall()
        self.addCleanup(self.inst.cleanup)
        self.args = os.path.join(self.dir, "args.txt")

    def recording_tool(self, name):
        # in the tool's env from the real table, so the stub follows a tool an env step moves (#195)
        self.inst.tool(toolrunner.TOOLS[name][0], name, 'echo "$@" > %s; exit 1' % self.args)

    def recorded(self):
        with open(self.args) as fh:
            return fh.read().split()

    def run_one(self, conf, **settings):
        settings.setdefault("installation_directory", self.inst.dir)
        return assemblypipeline.assemble_batch(assemblyconf.load_all([conf]), self.settings(**settings),
                                               log=self.lines.append)[0]

    def test_memory_goes_to_read_normalisation(self):
        self.inst.tool(toolrunner.TOOLS["interleave-reads.py"][0], "interleave-reads.py", "exit 0")
        self.recording_tool("normalize-by-median.py")
        result = self.run_one(self.conf("s", Reads_quality_filter="no"), memory_gb=4)
        self.assertEqual(result.stage, "2 (de novo assembly)")
        self.assertEqual(self.recorded()[self.recorded().index("-M") + 1], "4e9")   # #298: at most 4, whatever the setting (test_assembly_limits)

    def test_threads_go_to_the_aligner(self):
        # Stage 2 off, with its scaffolds already in the sample folder; stage 3 aligns to them.
        os.makedirs(os.path.join(self.batch_dir, "s", "2_spadesAssembly"))
        open(os.path.join(self.batch_dir, "s", "2_spadesAssembly", "scaffolds.fasta"), "w").close()
        for rel in ("src/scripts/assembly/utils/createCenterScaffold.py",
                    "src/scripts/assembly/utils/extractSeqByRange.py",
                    "src/scripts/assembly/utils/gapPrediction.py",
                    "data/merlinReference/merlinGenome_190000_200000_f.txt"):
            os.makedirs(os.path.dirname(os.path.join(self.inst.root, rel)), exist_ok=True)
            open(os.path.join(self.inst.root, rel), "w").close()
        self.inst.tool("condaCurrent", "python", "exit 0")   # bowtie2-build runs through it (#193, #195)
        self.recording_tool("bowtie2")
        result = self.run_one(self.conf("s", Reads_quality_filter="no", Denovo_assembly="no"), threads=7)
        self.assertEqual(result.stage, "3 (scaffolding)")
        self.assertEqual(self.recorded()[self.recorded().index("-p") + 1], "7")


ALL_STAGES_OFF = dict(Reads_quality_filter="no", Denovo_assembly="no", Scaffolding="no",
                      First_Consensus_call="no", Refine_assembly="no", Second_consensus_call="no")
# What each switched-off stage needs from an earlier run, plus an intermediate file in each folder.
EARLIER_RUN = ["2_spadesAssembly/scaffolds.fasta", "2_spadesAssembly/spades.log",
               "3_scaffoldsOrientation/finalScaffold.fasta", "3_scaffoldsOrientation/ragout-out/x.fasta",
               "4_createConsensus/s_genome.fasta", "4_createConsensus/test_sorted.bam",
               "5_refineAssembly/finalScaffold.fasta", "5_refineAssembly/test.sam",
               "6_createConsensus/s_genome.fasta", "6_createConsensus/pileup.txt"]


class IntermediateFiles(BatchFolder):
    """#129: with "Leave intermediate files: No" a completed sample's intermediate files are removed.

    Every stage is switched off with its output from an earlier run in place, so the sample completes
    without running a tool (stage 1 only links the reads in)."""

    def earlier_run(self, names=EARLIER_RUN):
        for name in names:
            path = os.path.join(self.batch_dir, "s", name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as fh:
                fh.write("x" * 100)

    def run_sample(self, keep_intermediate):
        conf = self.conf("s", **ALL_STAGES_OFF)
        return assemblypipeline.assemble_batch(assemblyconf.load_all([conf]),
                                               self.settings(keep_intermediate=keep_intermediate),
                                               log=self.lines.append)[0]

    def exists(self, name):
        return os.path.lexists(os.path.join(self.batch_dir, "s", name))

    def log_text(self):
        with open(os.path.join(self.batch_dir, "s", "logFile.log")) as fh:
            return fh.read()

    def test_no_removes_them_when_the_sample_completes(self):
        self.earlier_run()
        result = self.run_sample(keep_intermediate=False)
        self.assertTrue(result.ok, (result.stage, result.reason))
        for gone in ("2_spadesAssembly/spades.log", "3_scaffoldsOrientation/ragout-out", "4_createConsensus/test_sorted.bam",
                     "5_refineAssembly/test.sam", "6_createConsensus/pileup.txt"):
            self.assertFalse(self.exists(gone), gone)
        for kept in ("1_cleanReads/qualityFiltered_1.fq", "2_spadesAssembly/scaffolds.fasta",
                     "4_createConsensus/s_genome.fasta", "6_createConsensus/s_genome.fasta", "s.conf"):
            self.assertTrue(self.exists(kept), kept)
        self.assertIn("Intermediate files removed: 5 files, 0.0 MB (Leave intermediate files: No)\n",
                      self.log_text())

    def test_yes_keeps_them(self):
        self.earlier_run()
        self.assertTrue(self.run_sample(keep_intermediate=True).ok)
        for name in EARLIER_RUN:
            self.assertTrue(self.exists(name), name)
        self.assertNotIn("Intermediate files removed", self.log_text())

    def test_a_failed_sample_keeps_them_for_diagnosis(self):
        self.earlier_run([n for n in EARLIER_RUN if n != "6_createConsensus/s_genome.fasta"])
        result = self.run_sample(keep_intermediate=False)
        self.assertEqual((result.ok, result.stage), (False, "6 (final consensus)"))
        for name in EARLIER_RUN:
            if name != "6_createConsensus/s_genome.fasta":
                self.assertTrue(self.exists(name), name)
        self.assertNotIn("Intermediate files removed", self.log_text())


    @unittest.skipIf(os.geteuid() == 0, "root can delete from a read-only folder")
    def test_a_removal_error_is_a_warning_not_a_failure(self):
        # Best effort (#129): the genome is already delivered, so a file that can't be removed
        # mustn't fail the sample. The sample completes with a warning instead.
        self.earlier_run()
        locked = os.path.join(self.batch_dir, "s", "6_createConsensus")
        os.chmod(locked, 0o555)
        self.addCleanup(os.chmod, locked, 0o755)
        result = self.run_sample(keep_intermediate=False)

        self.assertTrue(result.ok, (result.stage, result.reason))
        self.assertEqual(result.warnings, ["intermediate files not all removed"])
        self.assertFalse(self.exists("FAILED"))
        self.assertTrue(self.exists("6_createConsensus/pileup.txt"))
        log = self.log_text()
        self.assertIn("WARNING! Intermediate files not all removed (Leave intermediate files: No): "
                      "PermissionError: ", log)
        self.assertNotIn("Intermediate files removed:", log)
        with open(os.path.join(self.batch_dir, batch.SUMMARY_NAME)) as fh:
            self.assertIn("s: intermediate files not all removed (see ", fh.read())



STAGES = ("_clean_reads", "_denovo_assembly", "_scaffold", "_first_consensus", "_refine_assembly", "_final_consensus")


class ReadsCalledAnything(BatchFolder):
    """#284: prinseq passes its input's path to `sh`, so every stage gets the conf's reads through links
    with plain names, in the sample's readLinks folder."""

    NAMES = ("assembly_1.fastq", "assembly_2.fastq", "fill_1.fastq", "fill_2.fastq")

    def setUp(self):
        super().setUp()
        self.seen = {}   # stage -> the read paths it got

    def conf(self, project="s", fill=True, **switches):
        """A conf whose reads are in an awkwardly named folder; without `fill`, no fill reads."""
        path = super().conf(project, **switches)
        self.reads = os.path.join(self.dir, "Smith & Jones (it's 2026); é")
        os.rename(os.path.join(self.dir, project + "_reads"), self.reads)
        with open(path) as fh:
            text = fh.read().replace(os.path.join(self.dir, project + "_reads"), self.reads)
        if not fill:
            text = "".join(line for line in text.splitlines(True) if "toFill" not in line)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def watch_stages(self, failing=None):
        """Replace the six stages: each records the reads it was given, and whether they can be read."""
        for name in STAGES:
            def stage(s, name=name):
                reads = (s.read1, s.read2, s.read1_toFill, s.read2_toFill)
                self.assertEqual(reads, (s.config.read1, s.config.read2, s.config.read1_to_fill, s.config.read2_to_fill))
                self.seen[name] = reads
                self.contents = [open(path).close() or os.path.realpath(path) for path in reads if path]
                s.ctx.stage = name
                if name == failing:
                    raise RuntimeError("stopped")
            real = getattr(assemblypipeline, name)
            setattr(assemblypipeline, name, stage)
            self.addCleanup(setattr, assemblypipeline, name, real)

    def run_sample(self, conf, **settings):
        return assemblypipeline.assemble_batch(assemblyconf.load_all([conf]), self.settings(**settings),
                                               log=self.lines.append)[0]

    def links(self):
        return os.path.join(self.batch_dir, "s", "readLinks")

    def user_reads(self):
        return [os.path.join(self.reads, n) for n in
                ("merlin_1.fastq", "merlin_2.fastq", "merlinVar_1.fastq", "merlinVar_2.fastq")]

    def test_every_stage_gets_the_links(self):
        self.watch_stages()
        result = self.run_sample(self.conf())
        self.assertTrue(result.ok, result.reason)
        expected = tuple(os.path.join(self.links(), n) for n in self.NAMES)
        self.assertEqual(self.seen, {name: expected for name in STAGES})
        self.assertEqual(self.contents, [os.path.realpath(p) for p in self.user_reads()])

    def test_a_conf_with_no_fill_reads(self):
        self.watch_stages()
        result = self.run_sample(self.conf(fill=False, Refine_assembly="no"))
        self.assertTrue(result.ok, result.reason)
        self.assertEqual(self.seen["_refine_assembly"][2:], (None, None))

    def test_the_log_shows_the_real_paths(self):
        self.watch_stages()
        self.run_sample(self.conf())
        with open(os.path.join(self.batch_dir, "s", "logFile.log")) as fh:
            log = fh.read()
        read1, read2, fill1, fill2 = self.user_reads()
        self.assertIn("Read1 fastq: %s\nRead2 fastq: %s\n" % (read1, read2), log)
        self.assertIn("Fill read1 fastq: %s\nFill read2 fastq: %s\n" % (fill1, fill2), log)

    def test_the_links_are_removed_when_the_sample_completes_and_the_reads_are_not(self):
        self.watch_stages()
        self.run_sample(self.conf())
        self.assertFalse(os.path.lexists(self.links()))
        for path in self.user_reads():
            with open(path) as fh:
                self.assertEqual(fh.read(), GOOD_RECORD)

    def test_they_are_kept_with_the_intermediate_files(self):
        self.watch_stages()
        self.run_sample(self.conf(), keep_intermediate=True)
        self.assertEqual(sorted(os.listdir(self.links())), sorted(self.NAMES))

    def test_a_failed_samples_links_are_replaced_by_the_next_run(self):
        self.watch_stages(failing="_refine_assembly")
        conf = self.conf()
        self.assertFalse(self.run_sample(conf).ok)
        self.assertEqual(sorted(os.listdir(self.links())), sorted(self.NAMES))
        os.remove(os.path.join(self.links(), "fill_2.fastq"))
        os.symlink("/nowhere/old.fastq", os.path.join(self.links(), "fill_2.fastq"))   # an earlier conf's reads
        self.run_sample(conf)
        self.assertEqual(self.contents, [os.path.realpath(p) for p in self.user_reads()])

    def test_with_filtering_off_stage_1_links_to_the_reads_themselves(self):
        # 1_cleanReads/qualityFiltered_*.fq is kept, so it mustn't go through links that are removed.
        for name in STAGES[1:]:
            real = getattr(assemblypipeline, name)
            setattr(assemblypipeline, name, lambda s: None)
            self.addCleanup(setattr, assemblypipeline, name, real)
        result = self.run_sample(self.conf(Reads_quality_filter="no"))
        self.assertTrue(result.ok, result.reason)
        for mate in "12":
            link = os.path.join(self.batch_dir, "s", "1_cleanReads", "qualityFiltered_%s.fq" % mate)
            self.assertEqual(os.readlink(link), os.path.join(self.reads, "merlin_%s.fastq" % mate))

    def test_a_folder_that_cant_hold_links_uses_the_reads_paths(self):
        # e.g. a USB disk formatted as exFAT: plainly named reads worked there before #284.
        self.watch_stages()
        conf = self.conf()

        def refuse(*args, **kwargs):
            raise PermissionError(1, "Operation not permitted")
        with unittest.mock.patch.object(assemblypipeline.os, "symlink", refuse):
            result = self.run_sample(conf)
        self.assertTrue(result.ok, result.reason)
        self.assertEqual(self.seen["_clean_reads"], tuple(self.user_reads()))
        with open(os.path.join(self.batch_dir, "s", "logFile.log")) as fh:
            self.assertIn("could not be linked", fh.read())


class LogFileText(BatchFolder):
    """#128: logFile.log's lines each end in a newline, and a failure is reported once, by the error.

    Every stage is switched off; whatever the off stages need from an earlier run is put in place up
    to the stage under test, so the sample fails there without running a tool."""

    STAGES = [   # stage, what it needs from an earlier run when off
        ("2 (de novo assembly)", "2_spadesAssembly/scaffolds.fasta"),
        ("3 (scaffolding)", "3_scaffoldsOrientation/finalScaffold.fasta"),
        ("4 (first consensus)", "4_createConsensus/s_genome.fasta"),
        ("5 (refine assembly)", "5_refineAssembly/finalScaffold.fasta"),
        ("6 (final consensus)", "6_createConsensus/s_genome.fasta"),
    ]

    def fail_in(self, index):
        """Run sample s with STAGES[index]'s output missing; return its result and logFile.log."""
        for _, name in self.STAGES[:index]:
            path = os.path.join(self.batch_dir, "s", name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as fh:
                fh.write(">x\nACGT\n")
        result = self.run_batch(self.conf("s", **ALL_STAGES_OFF))[0]
        with open(os.path.join(self.batch_dir, "s", "logFile.log")) as fh:
            return result, fh.read()

    def test_the_header_lines_each_have_their_own_line(self):
        result, text = self.fail_in(0)
        lines = [l for l in text.splitlines() if l.strip()]
        self.assertEqual([l.split(":")[0] for l in lines[:7]],
                         ["Date", "Sample name", "Read1 fastq", "Read2 fastq", "Fill read1 fastq",
                          "Fill read2 fastq", "Quality filtering"])
        self.assertEqual(lines[6], "Quality filtering: no")
        self.assertTrue(lines[2].endswith("merlin_1.fastq"), lines[2])
        self.assertEqual(text.count("ERROR in stage 2 (de novo assembly)"), 1)

    def test_a_stage_that_is_off_with_its_output_missing_fails_once_naming_the_file(self):
        for index, (stage, name) in enumerate(self.STAGES):
            with self.subTest(stage=stage):
                shutil.rmtree(self.batch_dir)
                os.mkdir(self.batch_dir)
                shutil.rmtree(os.path.join(self.dir, "s_reads"), ignore_errors=True)
                self.lines.clear()
                result, text = self.fail_in(index)
                self.assertFalse(result.ok)
                self.assertEqual(result.stage, stage)
                self.assertIn("./" + name, result.reason)
                for where, words in (("logFile.log", text), ("the window log", "\n".join(self.lines))):
                    self.assertNotIn("Now exiting", words, where)
                    self.assertNotIn("ERROR!", words, where)



CASAVA_1 = "@r1 1:N:0:1\nACGT\n+\nIIII\n"
CASAVA_2 = "@r1 2:N:0:1\nACGT\n+\nIIII\n"
PLAIN_2 = "@r1/2\nACGT\n+\nIIII\n"
# Stages 2-6 switched off with their outputs in the sample folder: the sample completes only if stage 1
# leaves it there.
LATER_STAGES = ["2_spadesAssembly/scaffolds.fasta", "3_scaffoldsOrientation/finalScaffold.fasta",
                "4_createConsensus/s_genome.fasta", "5_refineAssembly/finalScaffold.fasta",
                "6_createConsensus/s_genome.fasta"]


class StageOneWithFilteringOff(BatchFolder):
    """#132: with Reads_quality_filter no, stage 1 fills (first run) or reuses (re-run) 1_cleanReads/ and
    ends in the sample folder. The Casava rows run the real changeHeaderFormat.py through a fake
    installation whose python is this one."""

    def setUp(self):
        super().setUp()
        self.inst = FakeInstall()
        self.addCleanup(self.inst.cleanup)
        self.inst.tool("condaApp", "python", 'exec "%s" "$@"' % sys.executable)
        os.symlink(os.path.join(REPO, "src", "scripts"), os.path.join(self.inst.root, "src", "scripts"))
        self.sample = os.path.join(self.batch_dir, "s")
        for name in LATER_STAGES:
            self.put(name, ">x\nACGT\n")

    def put(self, name, text):
        path = os.path.join(self.sample, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)

    def run_sample(self, casava):
        conf = self.conf("s", read1_text=CASAVA_1 if casava else GOOD_RECORD, **ALL_STAGES_OFF)
        self.reads = os.path.join(self.dir, "s_reads")
        with open(os.path.join(self.reads, "merlin_2.fastq"), "w") as fh:
            fh.write(CASAVA_2 if casava else PLAIN_2)
        settings = self.settings(installation_directory=self.inst.dir, keep_intermediate=True)
        return assemblypipeline.assemble_batch(assemblyconf.load_all([conf]), settings,
                                               log=self.lines.append)[0]

    def clean(self, n):
        return os.path.join(self.sample, "1_cleanReads", "qualityFiltered_%d.fq" % n)

    def read(self, path):
        with open(path) as fh:
            return fh.read()

    def assertCompleted(self, result):
        self.assertTrue(result.ok, "%s: %s" % (result.stage, result.reason))

    def assertNoStrayCopies(self):
        self.assertEqual([n for n in os.listdir(self.sample) if n.startswith("qualityFiltered")], [])

    def test_first_run_plain_links_the_reads(self):
        self.assertCompleted(self.run_sample(casava=False))
        for n in (1, 2):
            self.assertEqual(os.readlink(self.clean(n)), os.path.join(self.reads, "merlin_%d.fastq" % n))
        self.assertNoStrayCopies()

    def test_first_run_casava_copies_and_converts(self):
        self.assertCompleted(self.run_sample(casava=True))
        self.assertFalse(os.path.islink(self.clean(1)))
        self.assertEqual(self.read(self.clean(1)), "@r1/1\nACGT\n+\nIIII\n")
        self.assertEqual(self.read(self.clean(2)), "@r1/2\nACGT\n+\nIIII\n")
        self.assertEqual(self.read(os.path.join(self.reads, "merlin_1.fastq")), CASAVA_1)   # the user's reads
        self.assertNoStrayCopies()

    def earlier_run(self):
        self.put("1_cleanReads/qualityFiltered_1.fq", "@earlier/1\nAAAA\n+\nIIII\n")
        self.put("1_cleanReads/qualityFiltered_2.fq", "@earlier/2\nAAAA\n+\nIIII\n")

    def assertReused(self):
        self.assertEqual(self.read(self.clean(1)), "@earlier/1\nAAAA\n+\nIIII\n")
        self.assertEqual(self.read(self.clean(2)), "@earlier/2\nAAAA\n+\nIIII\n")
        self.assertFalse(os.path.islink(self.clean(1)))
        self.assertNoStrayCopies()
        line = "Quality filtering off: using the reads already in 1_cleanReads/ from an earlier run"
        self.assertIn(line, "\n".join(self.lines))
        self.assertIn(line, self.read(os.path.join(self.sample, "logFile.log")))

    def test_re_run_plain_reuses_1_cleanReads(self):
        self.earlier_run()
        self.assertCompleted(self.run_sample(casava=False))
        self.assertReused()

    def test_re_run_casava_reuses_1_cleanReads(self):
        self.earlier_run()
        self.assertCompleted(self.run_sample(casava=True))
        self.assertReused()

    def test_re_run_with_a_file_missing_fails_in_stage_1(self):
        self.put("1_cleanReads/qualityFiltered_1.fq", "@earlier/1\nAAAA\n+\nIIII\n")
        result = self.run_sample(casava=False)
        self.assertFalse(result.ok)
        self.assertEqual(result.stage, "1 (clean reads)")
        self.assertIn("./1_cleanReads/qualityFiltered_2.fq", result.reason)


class FixCasavaNames(unittest.TestCase):
    """#132: one helper converts Casava 1.8 read names (`@r1 1:N:0:1`) to `/1` `/2`, in place."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.dir)
        self.inst = FakeInstall()
        self.addCleanup(self.inst.cleanup)
        self.inst.tool("condaApp", "python", 'exec "%s" "$@"' % sys.executable)
        os.symlink(os.path.join(REPO, "src", "scripts"), os.path.join(self.inst.root, "src", "scripts"))

    def pair(self, one, two):
        paths = []
        for n, text in ((1, one), (2, two)):
            paths.append(os.path.join(self.dir, "r_%d.fq" % n))
            with open(paths[-1], "w") as fh:
                fh.write(text)
        return paths

    def fix(self, r1, r2):
        from toolrunner import ToolRunner
        return assemblypipeline._fix_casava_names(r1, r2, ToolRunner(self.inst.dir), self.inst.dir)

    def test_a_casava_pair_is_converted(self):
        r1, r2 = self.pair(CASAVA_1, CASAVA_2)
        self.assertIs(self.fix(r1, r2), True)
        with open(r1) as fh:
            self.assertEqual(fh.read(), "@r1/1\nACGT\n+\nIIII\n")
        with open(r2) as fh:
            self.assertEqual(fh.read(), "@r1/2\nACGT\n+\nIIII\n")

    def test_a_plain_pair_is_left_alone(self):
        r1, r2 = self.pair(GOOD_RECORD, PLAIN_2)
        self.assertIs(self.fix(r1, r2), False)
        with open(r1) as fh:
            self.assertEqual(fh.read(), GOOD_RECORD)


if __name__ == "__main__":
    unittest.main()
