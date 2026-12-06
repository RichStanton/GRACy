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

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UTILS = os.path.join(REPO, "src", "scripts", "utils")
sys.path.insert(0, UTILS)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # test_toolrunner

import assemblyconf  # noqa: E402
import assemblypipeline  # noqa: E402
import batch  # noqa: E402
from test_toolrunner import FakeInstall  # noqa: E402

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


class OneSample(BatchFolder):

    def test_a_failing_sample_raises_and_gives_the_working_directory_back(self):
        config = assemblyconf.load(self.conf("cut", CUT_RECORD))
        os.chdir(self.dir)
        with self.assertRaises(ValueError) as cm:
            assemblypipeline.assemble_sample(config, self.settings(), log=self.lines.append)
        self.assertIn("record 1 is incomplete", str(cm.exception))
        self.assertEqual(os.getcwd(), self.dir)


class RunSettingsReachTheTools(BatchFolder):
    """With a fake installation whose tools record their arguments and then fail."""

    def setUp(self):
        super().setUp()
        self.inst = FakeInstall()
        self.addCleanup(self.inst.cleanup)
        self.args = os.path.join(self.dir, "args.txt")

    def recording_tool(self, name):
        self.inst.tool("conda", name, 'echo "$@" > %s; exit 1' % self.args)

    def recorded(self):
        with open(self.args) as fh:
            return fh.read().split()

    def run_one(self, conf, **settings):
        settings.setdefault("installation_directory", self.inst.dir)
        return assemblypipeline.assemble_batch(assemblyconf.load_all([conf]), self.settings(**settings),
                                               log=self.lines.append)[0]

    def test_memory_goes_to_read_normalisation(self):
        self.inst.tool("conda", "interleave-reads.py", "exit 0")
        self.recording_tool("normalize-by-median.py")
        result = self.run_one(self.conf("s", Reads_quality_filter="no"), memory_gb=12)
        self.assertEqual(result.stage, "2 (de novo assembly)")
        self.assertEqual(self.recorded()[self.recorded().index("-M") + 1], "12e9")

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
        self.inst.tool("conda", "python", "exit 0")   # bowtie2-build runs through it
        self.recording_tool("bowtie2")
        result = self.run_one(self.conf("s", Reads_quality_filter="no", Denovo_assembly="no"), threads=7)
        self.assertEqual(result.stage, "3 (scaffolding)")
        self.assertEqual(self.recorded()[self.recorded().index("-p") + 1], "7")


if __name__ == "__main__":
    unittest.main()
