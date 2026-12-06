"""The assembly window is a thin layer over the headless pipeline (#14, ADR-0007).

Driven offscreen. Needs PyQt5 (the bundled env); skipped where it isn't installed, as in CI. The
delegation tests replace `assemble_batch` with a recorder; the last test runs the real pipeline on a
sample that fails the input check, so the whole window path runs in about a second.
"""

import importlib.util
import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSEMBLY = os.path.join(REPO, "src", "scripts", "assembly", "assemblyQt.py")
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import batch  # noqa: E402

TEMPLATE = os.path.join(REPO, "tests", "fixtures", "smoke_assembly.conf.template")
GOOD_RECORD = "@r1/1\nACGT\n+\nIIII\n"


def _load():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("assemblyQt_window", ASSEMBLY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


try:
    assemblyQt = _load()
    _IMPORT_ERR = None
except Exception as exc:  # PyQt5 absent outside the bundled env (CI)
    assemblyQt, _IMPORT_ERR = None, exc


class TheWindowRunsNoPipelineItself(unittest.TestCase):
    """Source-level, so it runs without PyQt5 too: the stages and tools live in the pipeline."""

    def test_no_tool_or_stage_in_the_window(self):
        with open(ASSEMBLY) as fh:
            src = fh.read()
        for text in ("runner.run", "ToolRunner(", "ctx.stage =", "os.system(", "def assembleSample(",
                     "def bowtiePE(", "def consensusPortion(", "def bwaPE(", "SeqIO."):
            with self.subTest(text=text):
                self.assertNotIn(text, src)
        self.assertIn("assemblypipeline.assemble_batch(", src)


@unittest.skipUnless(assemblyQt is not None, "assemblyQt not importable: %s" % _IMPORT_ERR)
class WindowTestCase(unittest.TestCase):
    """A window with a batch folder of confs; its dialogs are recorded, not shown."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.batch_dir = os.path.join(self.dir, "batch")
        os.mkdir(self.batch_dir)
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        self.addCleanup(os.environ.__setitem__, "PATH", os.environ.get("PATH", ""))
        self.dialogs = []

        def record(box):
            self.dialogs.append((box.icon(), box.windowTitle(), box.text()))
            return 0
        exec_ = assemblyQt.QMessageBox.exec_
        assemblyQt.QMessageBox.exec_ = record
        self.addCleanup(setattr, assemblyQt.QMessageBox, "exec_", exec_)

        self.app = assemblyQt.QtWidgets.QApplication.instance() or assemblyQt.QtWidgets.QApplication([])
        self.form = assemblyQt.QtWidgets.QWidget()
        self.ui = assemblyQt.Ui_Form()
        self.ui.setupUi(self.form, REPO + "/")

    def conf(self, project, read1_text=GOOD_RECORD, extra=""):
        reads = os.path.join(self.dir, project + "_reads")
        os.mkdir(reads)
        for name in ("merlin_1.fastq", "merlin_2.fastq", "merlinVar_1.fastq", "merlinVar_2.fastq"):
            with open(os.path.join(reads, name), "w") as fh:
                fh.write(read1_text if name == "merlin_1.fastq" else GOOD_RECORD)
        with open(TEMPLATE) as fh:
            text = fh.read().replace("@READS@", reads).replace("Project_name\tmerlin", "Project_name\t" + project)
        path = os.path.join(self.batch_dir, project + ".conf")
        with open(path, "w") as fh:
            fh.write(text + extra)
        return path

    def select(self, *paths):
        """What the file dialog does when confs are picked."""
        self.ui.confFiles = list(paths)
        for path in paths:
            self.ui.selectedFilesArea.append(os.path.basename(path))

    def record_batches(self, results=()):
        calls = []

        def fake(configs, settings, log=print, on_sample=None):
            calls.append((configs, settings))
            return list(results)
        real = assemblyQt.assemblypipeline.assemble_batch
        assemblyQt.assemblypipeline.assemble_batch = fake
        self.addCleanup(setattr, assemblyQt.assemblypipeline, "assemble_batch", real)
        return calls


class TheWindowDelegates(WindowTestCase):

    def test_the_run_settings_come_from_the_dropdowns(self):
        calls = self.record_batches()
        self.select(self.conf("a"), self.conf("b"))
        self.ui.numThreadsCombo.setCurrentText("6")
        self.ui.memoryCombo.setCurrentText("16")
        self.ui.intermediateFilesCombo.setCurrentText("Yes")
        self.ui.performAssembly()

        self.assertEqual(len(calls), 1)
        configs, settings = calls[0]
        self.assertEqual([c.project_name for c in configs], ["a", "b"])
        self.assertEqual((settings.threads, settings.memory_gb, settings.keep_intermediate),
                         (6, 16, True))
        self.assertEqual(settings.installation_directory, REPO + "/")
        self.assertEqual(settings.batch_dir, self.batch_dir)   # the first conf's folder

    def test_an_invalid_batch_shows_its_problems_and_runs_nothing(self):
        calls = self.record_batches()
        self.select(self.conf("a", extra="Bogus_key\tyes\n"))
        self.ui.performAssembly()

        self.assertEqual(calls, [])
        self.assertEqual(len(self.dialogs), 1)
        self.assertEqual(self.dialogs[0][1], "Invalid configuration files")
        self.assertIn("Bogus_key", self.dialogs[0][2])

    def test_the_end_of_batch_dialog_shows_the_results(self):
        failed = batch.SampleResult("a", ok=False, stage="2 (de novo assembly)", reason="spades exited 1",
                                    marker="/x/a/FAILED")
        self.record_batches([failed])
        self.select(self.conf("a"))
        self.ui.performAssembly()

        self.assertEqual(len(self.dialogs), 1)
        icon, title, text = self.dialogs[0]
        self.assertEqual(title, "Assembly finished")
        self.assertEqual(text, batch.format_summary([failed]))
        self.assertEqual(icon, assemblyQt.QMessageBox.Warning)

    def test_warnings_make_the_dialog_a_warning_too(self):
        # #123: a sample that completed with a gap left open is something to check.
        self.record_batches([batch.SampleResult("a", ok=True, warnings=["1 gap left open"], log="/x/a/logFile.log")])
        self.select(self.conf("a"))
        self.ui.performAssembly()
        self.assertEqual(self.dialogs[0][0], assemblyQt.QMessageBox.Warning)

    def test_a_clean_batch_is_information(self):
        self.record_batches([batch.SampleResult("a", ok=True)])
        self.select(self.conf("a"))
        self.ui.performAssembly()
        self.assertEqual(self.dialogs[0][0], assemblyQt.QMessageBox.Information)


class TheWindowRunsARealBatch(WindowTestCase):

    def test_a_sample_that_fails_the_input_check(self):
        self.select(self.conf("cut", read1_text="@r1/1\nACGT\n"))
        os.chdir(self.dir)
        self.ui.performAssembly()

        self.assertTrue(os.path.isfile(os.path.join(self.batch_dir, "cut", batch.MARKER_NAME)))
        self.assertEqual(len(self.dialogs), 1)
        self.assertIn("0 of 1 samples completed", self.dialogs[0][2])
        self.assertIn("cut FAILED in stage input check", self.ui.logArea.toPlainText())
        self.assertIn("cut.conf  <---", self.ui.selectedFilesArea.toPlainText())
        # As before #14, the window is left in the batch folder, where its file dialog opens next.
        self.assertEqual(os.getcwd(), self.batch_dir)


if __name__ == "__main__":
    unittest.main()
