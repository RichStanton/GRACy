"""The assembly window is a thin layer over the headless pipeline (#14, ADR-0007).

Driven offscreen. Needs PyQt5 (the app env, src/condaApp); skipped where it isn't installed. The
delegation tests replace `assemble_batch` with a recorder; the last test runs the real pipeline on a
sample that fails the input check, so the whole window path runs in about a second.
"""

import importlib.util
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSEMBLY = os.path.join(REPO, "src", "scripts", "assembly", "assemblyQt.py")
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import batch  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import heldbatch  # noqa: E402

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
except Exception as exc:  # PyQt5 absent outside the app env (src/condaApp)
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

    def replace_batch(self, fake):
        real = assemblyQt.assemblypipeline.assemble_batch
        assemblyQt.assemblypipeline.assemble_batch = fake
        self.addCleanup(setattr, assemblyQt.assemblypipeline, "assemble_batch", real)

    def wait_until(self, condition, timeout=10):
        """Run the GUI's event loop until `condition()` holds; fail after `timeout` seconds."""
        end = time.monotonic() + timeout
        while not condition():
            if time.monotonic() > end:
                self.fail("timed out waiting")
            self.app.processEvents()
            time.sleep(0.005)

    def run_batch(self):
        """Press Run and wait for the end-of-batch dialog."""
        before = len(self.dialogs)
        self.ui.performAssembly()
        self.wait_until(lambda: len(self.dialogs) > before)


class TheWindowStaysResponsive(WindowTestCase):
    """#126: the batch runs off the GUI thread, so the window repaints and answers while it runs."""

    def test_a_timer_keeps_firing_during_the_batch(self):
        ticks = []
        timer = assemblyQt.QtCore.QTimer()
        timer.timeout.connect(lambda: ticks.append(1))
        timer.start(10)
        self.addCleanup(timer.stop)
        during = []

        def slow(configs, settings, log=print, on_sample=None):
            start = len(ticks)
            time.sleep(0.5)
            during.append(len(ticks) - start)
            return [batch.SampleResult("a", ok=True)]
        self.replace_batch(slow)
        self.select(self.conf("a"))
        self.run_batch()
        self.assertGreater(during[0], 5)

    def test_log_lines_and_the_current_sample_arrive_in_order(self):
        seen = []
        self.ui.logArea.textChanged.connect(
            lambda: seen.append(("log", self.ui.logArea.toPlainText().splitlines()[-1])))
        self.ui.selectedFilesArea.textChanged.connect(
            lambda: seen.append(("conf", self.ui.selectedFilesArea.toPlainText())))

        def chatty(configs, settings, log=print, on_sample=None):
            for config in configs:
                on_sample(config)
                for i in range(200):
                    log("%s line %d" % (config.project_name, i))
            return [batch.SampleResult(c.project_name, ok=True) for c in configs]
        self.replace_batch(chatty)
        self.select(self.conf("a"), self.conf("b"))
        seen.clear()
        self.run_batch()

        logged = [text for kind, text in seen if kind == "log"]
        self.assertEqual(logged, ["%s line %d" % (p, i) for p in "ab" for i in range(200)])
        # The highlight moves to b before b's first line.
        marks = [(kind, text) for kind, text in seen if kind == "conf" and "<---" in text]
        self.assertEqual(marks[-1][1], "a.conf\nb.conf  <---")
        self.assertLess(seen.index(marks[-1]), seen.index(("log", "b line 0")))
        self.assertGreater(seen.index(marks[-1]), seen.index(("log", "a line 199")))


class DuringABatch(WindowTestCase):
    """#126: a batch that waits, on its own thread, until the test lets it finish."""

    def setUp(self):
        super().setUp()
        self.started, self.release = threading.Event(), threading.Event()
        self.addCleanup(heldbatch.release_and_wait, self)   # #207: the batch ends while the window exists

        def held(configs, settings, log=print, on_sample=None):
            self.started.set()
            self.release.wait(10)
            return [batch.SampleResult("a", ok=True)]
        self.replace_batch(held)
        self.select(self.conf("a"))
        self.ui.performAssembly()
        self.wait_until(self.started.is_set)

    def finish(self):
        self.release.set()
        self.wait_until(lambda: self.dialogs)

    def inputs(self):
        ui = self.ui
        return [w.isEnabled() for w in (ui.runButton, ui.inputFileButton, ui.createSamplesButton,
                                        ui.numThreadsCombo, ui.memoryCombo, ui.intermediateFilesCombo)]

    def test_the_inputs_are_disabled_and_run_says_running(self):
        self.assertEqual(self.inputs(), [False] * 6)
        self.assertEqual(self.ui.runButton.text(), "Running\u2026")
        self.finish()

    def test_closing_is_refused_until_it_finishes(self):
        self.form.show()
        self.assertFalse(self.form.close())
        self.assertTrue(self.form.isVisible())
        self.assertEqual(len(self.dialogs), 1)
        icon, title, text = self.dialogs[0]
        self.assertEqual(icon, assemblyQt.QMessageBox.Information)
        self.assertIn("A batch is running. The window can be closed when it finishes.", text)
        self.assertIn("Ctrl-C in the terminal GRACy was started from", text)
        self.release.set()
        self.wait_until(lambda: len(self.dialogs) == 2)
        self.assertTrue(self.form.close())

    def test_the_inputs_come_back_when_it_finishes(self):
        self.finish()
        self.assertEqual(self.inputs(), [True] * 6)
        self.assertEqual(self.ui.runButton.text(), "Run")
        self.assertEqual(os.getcwd(), self.batch_dir)
        self.assertEqual(self.dialogs[0][:2], (assemblyQt.QMessageBox.Information, "Assembly finished"))


class APipelineCrash(WindowTestCase):
    """#126: an exception escaping the pipeline is a bug; the window says so instead of hanging."""

    def test_it_is_reported_and_the_window_can_be_used_again(self):
        def broken(configs, settings, log=print, on_sample=None):
            log("first sample done")
            raise RuntimeError("boom")
        self.replace_batch(broken)
        self.select(self.conf("a"))
        self.run_batch()

        self.assertEqual(self.dialogs, [(assemblyQt.QMessageBox.Critical, "Assembly stopped",
                                         "Assembly stopped unexpectedly. Samples that had finished keep "
                                         "their results; see the log for details.")])
        log = self.ui.logArea.toPlainText()
        self.assertIn("first sample done", log)
        self.assertIn("Assembly stopped: RuntimeError: boom", log)
        self.assertIn("Traceback (most recent call last)", log)
        self.assertIn('raise RuntimeError("boom")', log)
        self.assertTrue(self.ui.runButton.isEnabled())
        self.assertEqual(self.ui.runButton.text(), "Run")


@unittest.skipUnless(assemblyQt is not None, "assemblyQt not importable: %s" % _IMPORT_ERR)
class CtrlCInTheTerminal(unittest.TestCase):
    """#126: the window can't be closed mid-batch, so Ctrl-C in the terminal must still end GRACy.
    Python's own handler would only raise KeyboardInterrupt once Qt hands control back, which a
    running batch never does."""

    def test_it_ends_the_module(self):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from test_module_scaling import open_window
        self.assertTrue(open_window("assembly/assemblyQt.py")["ctrl_c_ends_it"])


class TheStartingValues(WindowTestCase):
    """#298: the window started at 1 thread and 2 GB, and offered 2 GB, which assembly can't run in."""

    def test_threads_and_memory(self):
        self.assertEqual(self.ui.numThreadsCombo.currentText(), str(min(4, os.cpu_count())))
        self.assertEqual(self.ui.memoryCombo.currentText(), "8")
        self.assertEqual([self.ui.memoryCombo.itemText(i) for i in range(self.ui.memoryCombo.count())],
                         ["4", "8", "16", "32"])
        self.assertEqual(self.ui.label_3.text(), "Memory limit (GB)")


class TheWindowDelegates(WindowTestCase):

    def test_the_run_settings_come_from_the_dropdowns(self):
        calls = self.record_batches()
        self.select(self.conf("a"), self.conf("b"))
        self.ui.numThreadsCombo.setCurrentText("6")
        self.ui.memoryCombo.setCurrentText("16")
        self.ui.intermediateFilesCombo.setCurrentText("Yes")
        self.run_batch()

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
        self.run_batch()

        self.assertEqual(calls, [])
        self.assertEqual(len(self.dialogs), 1)
        self.assertEqual(self.dialogs[0][1], "Invalid configuration files")
        self.assertIn("Bogus_key", self.dialogs[0][2])

    def test_a_batch_folder_the_tools_cant_handle_runs_nothing(self):
        # #284: the batch folder is the confs' folder, so that's what the message is about.
        self.batch_dir = os.path.join(self.dir, "Smith & Jones")
        os.mkdir(self.batch_dir)
        calls = self.record_batches()
        self.select(self.conf("a"))
        self.ui.performAssembly()

        self.assertEqual(calls, [])
        self.assertTrue(self.ui.runButton.isEnabled())
        self.assertEqual(os.listdir(self.batch_dir), ["a.conf"])
        self.assertEqual(len(self.dialogs), 1)
        text = self.dialogs[0][2]
        self.assertIn("configuration files' folder", text)
        self.assertIn('contains a space and "&"', text)
        self.assertIn("Move them to a folder whose path has neither", text)
        self.assertIn(text, self.ui.logArea.toPlainText())

    def test_the_end_of_batch_dialog_shows_the_results(self):
        failed = batch.SampleResult("a", ok=False, stage="2 (de novo assembly)", reason="spades exited 1",
                                    marker="/x/a/FAILED")
        self.record_batches([failed])
        self.select(self.conf("a"))
        self.run_batch()

        self.assertEqual(len(self.dialogs), 1)
        icon, title, text = self.dialogs[0]
        self.assertEqual(title, "Assembly finished")
        self.assertEqual(text, batch.format_summary([failed]))
        self.assertEqual(icon, assemblyQt.QMessageBox.Warning)

    def test_warnings_make_the_dialog_a_warning_too(self):
        # #123: a sample that completed with a gap left open is something to check.
        self.record_batches([batch.SampleResult("a", ok=True, warnings=["1 gap left open"], log="/x/a/logFile.log")])
        self.select(self.conf("a"))
        self.run_batch()
        self.assertEqual(self.dialogs[0][0], assemblyQt.QMessageBox.Warning)

    def test_a_clean_batch_is_information(self):
        self.record_batches([batch.SampleResult("a", ok=True)])
        self.select(self.conf("a"))
        self.run_batch()
        self.assertEqual(self.dialogs[0][0], assemblyQt.QMessageBox.Information)


class CreatingSamplesFromReads(WindowTestCase):
    """#191: "Create samples from reads…" opens a dialog over assemblyconf.plan_confs; Create writes the
    confs into the chosen folder and loads them as the window's selection, Cancel writes nothing."""

    def setUp(self):
        super().setUp()
        self.reads = []
        folder = os.path.join(self.dir, "reads")
        os.mkdir(folder)
        for prefix in ("S1_nh_tr", "S1_nh_tr_dd", "S2_nh_tr", "S2_nh_tr_dd"):
            for mate in ("1", "2"):
                path = os.path.join(folder, "%s_%s.fastq" % (prefix, mate))
                with open(path, "w") as fh:
                    fh.write(GOOD_RECORD)
                if prefix.endswith("_dd"):
                    self.reads.append(path)
        self.opened = []

    def drive(self, steps):
        """Replace the dialog's exec_ with `steps(dialog)`, which returns its result."""
        def exec_(dialog):
            self.opened.append(dialog)
            return steps(dialog)
        real = assemblyQt.CreateSamplesDialog.exec_
        assemblyQt.CreateSamplesDialog.exec_ = exec_
        self.addCleanup(setattr, assemblyQt.CreateSamplesDialog, "exec_", real)
        self.ui.createSamplesButton.click()

    def fill_in(self, dialog):
        dialog.setAssemblyReads(self.reads)
        dialog.outputEntry.setText(self.batch_dir)

    def test_the_button(self):
        self.assertEqual(self.ui.createSamplesButton.text(), "Create samples\nfrom reads\u2026")
        self.drive(lambda dialog: assemblyQt.QtWidgets.QDialog.Rejected)
        self.assertEqual(len(self.opened), 1)

    def test_the_dialog_starts_empty_with_the_bundled_template(self):
        def check(dialog):
            self.assertEqual(dialog.templateEntry.text(),
                             os.path.join(REPO, "src", "scripts", "assembly", "assembly.conf"))
            self.assertEqual(dialog.outputEntry.text(), "")
            self.assertEqual(dialog.outputEntry.placeholderText(), "No folder selected")
            self.assertFalse(dialog.createButton.isEnabled())
            self.assertIn("No assembly reads selected", dialog.problemsArea.toPlainText())
            self.assertIn("No output folder selected", dialog.problemsArea.toPlainText())
            return assemblyQt.QtWidgets.QDialog.Rejected
        self.drive(check)

    def test_the_preview(self):
        os.mkdir(os.path.join(self.batch_dir, "S2"))

        def check(dialog):
            self.fill_in(dialog)
            self.assertTrue(dialog.createButton.isEnabled())
            self.assertEqual(dialog.problemsArea.toPlainText(), "")
            table = dialog.preview
            self.assertEqual(table.rowCount(), 2)
            rows = [[table.item(r, c).text() for c in range(table.columnCount())] for r in range(2)]
            self.assertEqual(rows[0][0], "S1")
            self.assertIn("S1_nh_tr_dd_1.fastq", rows[0][1])
            self.assertIn("S1_nh_tr_1.fastq", rows[0][2])
            self.assertIn("_dd sibling", rows[0][3])
            self.assertIn("already has output; stages switched on will re-run", rows[1][4])
            self.assertIn("2 pairs", dialog.assemblyLabel.text())
            return assemblyQt.QtWidgets.QDialog.Rejected
        self.drive(check)

    def test_a_problem_disables_create(self):
        def check(dialog):
            self.fill_in(dialog)
            dialog.setAssemblyReads(self.reads[:3])
            self.assertFalse(dialog.createButton.isEnabled())
            self.assertIn("a read 1 with no read 2", dialog.problemsArea.toPlainText())
            return assemblyQt.QtWidgets.QDialog.Rejected
        self.drive(check)

    def test_an_output_folder_the_tools_cant_handle_disables_create(self):   # #284
        def check(dialog):
            self.fill_in(dialog)
            dialog.outputEntry.setText(os.path.join(self.dir, "my batch"))
            self.assertFalse(dialog.createButton.isEnabled())
            self.assertIn("The output folder's path contains a space", dialog.problemsArea.toPlainText())
            return assemblyQt.QtWidgets.QDialog.Rejected
        self.drive(check)
        self.assertEqual(os.listdir(self.batch_dir), [])

    def test_no_fill_reads(self):
        def check(dialog):
            self.fill_in(dialog)
            dialog.noFillBox.setChecked(True)
            self.assertFalse(dialog.fillButton.isEnabled())
            dialog.createButton.click()
            return dialog.result()
        self.drive(check)
        with open(os.path.join(self.batch_dir, "S1.conf")) as fh:
            text = fh.read()
        self.assertIn("Refine_assembly\tno\n", text)
        self.assertNotIn("toFill", text)

    def test_create_writes_the_confs_and_loads_them(self):
        def create(dialog):
            self.fill_in(dialog)
            dialog.createButton.click()
            return dialog.result()
        self.drive(create)
        written = [os.path.join(self.batch_dir, "S1.conf"), os.path.join(self.batch_dir, "S2.conf")]
        self.assertEqual(sorted(os.listdir(self.batch_dir)), ["S1.conf", "S2.conf"])
        self.assertEqual(self.ui.confFiles, written)
        self.assertEqual(self.ui.selectedFilesArea.toPlainText(), "S1.conf\nS2.conf")
        log = self.ui.logArea.toPlainText()
        for path in written:
            self.assertIn(path, log)
        self.assertIn("2 configuration files pass the check", log)
        self.assertEqual(self.dialogs, [])
        calls = self.record_batches()
        self.run_batch()
        self.assertEqual([c.project_name for c in calls[0][0]], ["S1", "S2"])
        self.assertEqual(calls[0][1].batch_dir, self.batch_dir)

    def test_cancel_writes_nothing(self):
        self.select(self.conf("a"))
        before = list(self.ui.confFiles)

        def cancel(dialog):
            self.fill_in(dialog)
            return assemblyQt.QtWidgets.QDialog.Rejected
        self.drive(cancel)
        self.assertEqual(sorted(os.listdir(self.batch_dir)), ["a.conf"])
        self.assertEqual(self.ui.confFiles, before)


class TheWindowRunsARealBatch(WindowTestCase):

    def test_a_sample_that_fails_the_input_check(self):
        self.select(self.conf("cut", read1_text="@r1/1\nACGT\n"))
        os.chdir(self.dir)
        self.run_batch()

        self.assertTrue(os.path.isfile(os.path.join(self.batch_dir, "cut", batch.MARKER_NAME)))
        self.assertEqual(len(self.dialogs), 1)
        self.assertIn("0 of 1 samples completed", self.dialogs[0][2])
        self.assertIn("cut FAILED in stage input check", self.ui.logArea.toPlainText())
        self.assertIn("cut.conf  <---", self.ui.selectedFilesArea.toPlainText())
        # As before #14, the window is left in the batch folder, where its file dialog opens next.
        self.assertEqual(os.getcwd(), self.batch_dir)


if __name__ == "__main__":
    unittest.main()
