"""The ENA submission window is a thin layer over the headless pipeline (#137, ADR-0007), and runs it
off the GUI thread (#142, as #126 does for assembly).

Driven offscreen with `submit_batch` replaced by fakes, which run on the window's worker thread. Needs
PyQt5 (the app env, src/condaApp); skipped where it isn't installed.
"""

import contextlib
import importlib.util
import io
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINDOW = os.path.join(REPO, "src", "scripts", "dbsubmission", "dbsubmissionQt.py")
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import batch  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import heldbatch  # noqa: E402
from outputfolder import ChoosingTheOutputFolder  # noqa: E402
from selectingfiles import SelectingFiles  # noqa: E402


def _load():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("dbsubmissionQt_window", WINDOW)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


try:
    window = _load()
    _IMPORT_ERR = None
except Exception as exc:  # PyQt5 absent outside the app env (src/condaApp)
    window, _IMPORT_ERR = None, exc


INPUTS = ("pushButton_6", "sampleToSubmitButton", "projectInfoButton", "sampleInfoButton", "readsInfoButton",
          "projectInfoEntry", "sampleInfoEntry", "readsInfoEntry", "usernameEntry", "passwordEntry",
          "testSubmissionCombo", "newProjectCombo", "newSampleCombo", "outputFolderEntry", "outputFolderButton")
OUTPUT = "/t/results"
PASSWORD = "s3cret-Pw"


@unittest.skipUnless(window is not None, "dbsubmissionQt not importable: %s" % _IMPORT_ERR)
class WindowTestCase(unittest.TestCase):
    """A window whose dialogs are recorded, not shown, and whose pipeline is a recorder."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.dir)
        self.addCleanup(os.environ.__setitem__, "PATH", os.environ.get("PATH", ""))
        self.dialogs = []

        def record(box):
            self.dialogs.append((box.icon(), box.windowTitle(), box.text(), box.detailedText()))
            return 0
        self.patch(window.QMessageBox, "exec_", record)
        self.patch(window.qtbatch.QMessageBox, "exec_", record)

        self.calls, self.results, self.raises = [], [], None

        def fake(pairs, settings, log=print, on_sample=None):
            self.calls.append((pairs, settings))
            if self.raises:
                raise self.raises
            for pair in pairs:
                on_sample(pair)
            return list(self.results)
        self.patch(window.dbsubmissionpipeline, "submit_batch", fake)

        self.app = window.QtWidgets.QApplication.instance() or window.QtWidgets.QApplication([])
        self.form = window.QtWidgets.QWidget()
        self.ui = window.Ui_Form()
        self.ui.setupUi(self.form, REPO + "/")

    def patch(self, owner, name, value):
        old = getattr(owner, name)
        setattr(owner, name, value)
        self.addCleanup(setattr, owner, name, old)

    def select(self, *prefixes):
        """What the file dialog does when the pairs are picked."""
        self.ui.onlyfiles = [("/r/%s_1.fastq.gz" % p, "/r/%s_2.fastq.gz" % p) for p in prefixes]
        for p in prefixes:
            self.ui.selectedFilesArea.append(p)

    def fill(self):
        self.ui.projectInfoEntry.setText("/t/project.tsv")
        self.ui.sampleInfoEntry.setText("/t/samples.tsv")
        self.ui.readsInfoEntry.setText("/t/reads.tsv")
        self.ui.usernameEntry.setText("Webin-1")
        self.ui.passwordEntry.setText(PASSWORD)
        self.ui.outputFolderEntry.setText(OUTPUT)

    def wait_until(self, condition, timeout=10):
        """Run the GUI's event loop until `condition()` holds; fail after `timeout` seconds."""
        end = time.monotonic() + timeout
        while not condition():
            if time.monotonic() > end:
                self.fail("timed out waiting")
            self.app.processEvents()
            time.sleep(0.005)

    def press_submit(self):
        """Press Submit; if a batch started, wait for its end-of-batch (or stop, or crash) dialog."""
        before = len(self.dialogs)
        self.ui.submitSamples()
        if self.ui.batch is not None and self.ui.batch.running:
            self.wait_until(lambda: len(self.dialogs) > before)

    def inputs(self):
        return {name: getattr(self.ui, name).isEnabled() for name in INPUTS}


class ChoosingTheReads(SelectingFiles, WindowTestCase):
    """#145: the chosen files are paired by name; any file that can't be paired refuses the selection."""
    window = window
    GZ = True


class ACancelledFileDialog(WindowTestCase):
    """#165: a cancelled dialog raised IndexError in selectFiles (onlyfiles[0] on no pairs), which aborts
    the window under PyQt 5.9; and the input folder was kept from the earlier selection."""

    def cancel(self):
        self.patch(window.QFileDialog, "getOpenFileNames", staticmethod(lambda *a, **k: ([], "")))
        self.ui.selectFiles()

    def test_it_clears_the_selection_and_raises_nothing(self):
        self.patch(window.QFileDialog, "getOpenFileNames",
                   staticmethod(lambda *a, **k: (["/r/a_1.fastq.gz", "/r/a_2.fastq.gz"], "")))
        self.ui.selectFiles()
        self.cancel()
        self.assertEqual(self.ui.onlyfiles, [])
        self.assertEqual(self.ui.selectedFilesArea.toPlainText(), "")

    def test_submit_after_it_says_no_reads_were_selected(self):
        self.cancel()
        self.fill()
        self.press_submit()
        self.assertEqual(self.calls, [])
        self.assertEqual([d[2] for d in self.dialogs], ["No fastq files has been selected."])


class TheCurrentSample(WindowTestCase):
    """#165: the sample being submitted is marked the same way whatever its file name style (it was
    "  <--- " for _1.fastq.gz, "  <---" for the rest)."""

    def test_each_name_style_gets_the_same_marker(self):
        self.ui.onlyfiles = [("/r/a_1.fastq.gz", "/r/a_2.fastq.gz"), ("/r/b_R1_001.fastq.gz", "/r/b_R2_001.fastq.gz"),
                             ("/r/c_1.fq.gz", "/r/c_2.fq.gz"), ("/r/d_R1_001.fq.gz", "/r/d_R2_001.fq.gz")]
        for current in "abcd":
            with self.subTest(current=current):
                self.ui.refreshTextArea(current)
                self.assertEqual(self.ui.selectedFilesArea.toPlainText().split("\n"),
                                 [p + ("  <---" if p == current else "") for p in "abcd"])


class TheOutputFolder(ChoosingTheOutputFolder, WindowTestCase):
    """#163: the batch folder is chosen, as in #150's windows; it was the folder GRACy started from."""
    window = window

    def pick_inputs(self):
        self.select("a")
        self.fill()
        self.ui.outputFolderEntry.setText("")

    def press_run_button(self):
        self.press_submit()


class TheWindowDelegates(WindowTestCase):

    def test_the_run_settings_come_from_the_fields(self):
        self.select("b", "a")
        self.fill()
        for combo, value in (("testSubmissionCombo", "No"), ("newProjectCombo", "Yes"), ("newSampleCombo", "No")):
            getattr(self.ui, combo).setCurrentText(value)
        self.press_submit()
        self.assertEqual(len(self.calls), 1)
        pairs, settings = self.calls[0]
        self.assertEqual(pairs, [("/r/b_1.fastq.gz", "/r/b_2.fastq.gz"), ("/r/a_1.fastq.gz", "/r/a_2.fastq.gz")])
        self.assertEqual(settings, window.dbsubmissionpipeline.RunSettings(
            test_submission=False, new_project=True, new_samples=False, project_table="/t/project.tsv",
            sample_table="/t/samples.tsv", reads_table="/t/reads.tsv", username="Webin-1", password=PASSWORD,
            batch_dir=OUTPUT, input_dir="/r", installation_directory=REPO + "/"))

    def test_a_missing_input_shows_the_first_problem_and_runs_nothing(self):
        self.select("a")
        self.fill()
        self.ui.passwordEntry.setText("")
        self.press_submit()
        self.assertEqual(self.calls, [])
        self.assertIsNone(self.ui.batch)
        self.assertEqual(self.inputs(), dict.fromkeys(INPUTS, True))
        self.assertEqual(self.dialogs, [(window.QMessageBox.Warning, "Warning", "A valid ENA password was not provided",
                                         "You should insert your ENA username and password (see manual) ")])

    def finished(self, results):
        self.results = results
        self.select("a")
        self.fill()
        self.press_submit()
        self.assertEqual(len(self.dialogs), 1)
        icon, title, text, _ = self.dialogs[0]
        self.assertEqual(title, "ENA submission finished")
        self.assertEqual(text, batch.format_summary(results))
        return icon

    def test_a_clean_batch_is_information(self):
        self.assertEqual(self.finished([batch.SampleResult("a", ok=True)]), window.QMessageBox.Information)

    def test_a_failed_sample_makes_it_a_warning(self):
        failed = batch.SampleResult("a", ok=False, stage="reads submission", reason="bad", marker="/o/a_FAILED")
        self.assertEqual(self.finished([failed]), window.QMessageBox.Warning)

    def test_log_lines_reach_the_log_area_and_the_terminal(self):
        def fake(pairs, settings, log=print, on_sample=None):
            log("Submitting reads for sample a....\n")
            return []
        self.patch(window.dbsubmissionpipeline, "submit_batch", fake)
        self.select("a")
        self.fill()
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.press_submit()
        self.assertIn("Submitting reads for sample a....", self.ui.logArea.toPlainText())
        self.assertIn("Submitting reads for sample a....", printed.getvalue())


class AStop(WindowTestCase):
    """#142 decision 1: the pipeline's pre-loop stops are expected, not crashes: today's Warning."""

    def test_it_shows_todays_stop_dialog_and_log_line(self):
        self.raises = window.dbsubmissionpipeline.SubmissionStopped(
            "The project could not be created: nothing was submitted.\nboom", "See project_logFile.txt …")
        self.select("a")
        self.fill()
        self.press_submit()
        self.assertEqual(self.dialogs, [(window.QMessageBox.Warning, "ENA submission stopped",
                                         "The project could not be created: nothing was submitted.\nboom",
                                         "See project_logFile.txt …")])
        self.assertIn("The project could not be created", self.ui.logArea.toPlainText())
        self.assertEqual(self.inputs(), dict.fromkeys(INPUTS, True))
        self.assertEqual(self.ui.pushButton_6.text(), "Submit")

    def test_the_password_is_hidden_in_a_stop(self):
        self.raises = window.dbsubmissionpipeline.SubmissionStopped(
            "curl failed with %s" % PASSWORD, "the command was curl -u Webin-1:%s" % PASSWORD)
        self.select("a")
        self.fill()
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.press_submit()
        _, _, text, detail = self.dialogs[0]
        for where in (text, detail, self.ui.logArea.toPlainText(), printed.getvalue()):
            self.assertNotIn(PASSWORD, where)
        self.assertEqual((text, detail), ("curl failed with <hidden>", "the command was curl -u Webin-1:<hidden>"))


class TheWindowStaysResponsive(WindowTestCase):
    """#142: the batch runs off the GUI thread, so the window repaints and answers while it runs."""

    def test_a_timer_keeps_firing_during_the_batch(self):
        ticks, during = [], []
        timer = window.QtCore.QTimer()
        timer.timeout.connect(lambda: ticks.append(1))
        timer.start(10)
        self.addCleanup(timer.stop)

        def slow(pairs, settings, log=print, on_sample=None):
            start = len(ticks)
            time.sleep(0.5)
            during.append(len(ticks) - start)
            return [batch.SampleResult("a", ok=True)]
        self.patch(window.dbsubmissionpipeline, "submit_batch", slow)
        self.select("a")
        self.fill()
        self.press_submit()
        self.assertGreater(during[0], 5)

    def test_log_lines_and_the_current_sample_arrive_in_order(self):
        seen = []
        self.ui.logArea.textChanged.connect(
            lambda: seen.append(("log", self.ui.logArea.toPlainText().splitlines()[-1])))
        self.ui.selectedFilesArea.textChanged.connect(
            lambda: seen.append(("pair", self.ui.selectedFilesArea.toPlainText())))

        def chatty(pairs, settings, log=print, on_sample=None):
            for pair in pairs:
                on_sample(pair)
                name = os.path.basename(pair[0])[:-len("_1.fastq.gz")]
                for i in range(200):
                    log("%s line %d" % (name, i))
            return [batch.SampleResult("b", ok=True), batch.SampleResult("a", ok=True)]
        self.patch(window.dbsubmissionpipeline, "submit_batch", chatty)
        self.select("b", "a")
        self.fill()
        seen.clear()
        self.press_submit()

        logged = [text for kind, text in seen if kind == "log"]
        self.assertEqual(logged, ["%s line %d" % (p, i) for p in "ba" for i in range(200)])
        # refreshTextArea rebuilds the list a line at a time: only whole lists count
        marks = [text for kind, text in seen if kind == "pair" and "<---" in text and text.count("\n") == 1]
        first, second = "b  <---\na", "b\na  <---"
        self.assertEqual((marks[0], marks[-1]), (first, second))
        self.assertLess(seen.index(("pair", first)), seen.index(("log", "b line 0")))
        self.assertGreater(seen.index(("pair", second)), seen.index(("log", "b line 199")))
        self.assertLess(seen.index(("pair", second)), seen.index(("log", "a line 0")))


class DuringABatch(WindowTestCase):
    """#142: a batch that waits, on its own thread, until the test lets it finish."""

    def setUp(self):
        super().setUp()
        self.started, self.release = threading.Event(), threading.Event()
        self.addCleanup(heldbatch.release_and_wait, self)   # #207: the batch ends while the window exists

        def held(pairs, settings, log=print, on_sample=None):
            self.started.set()
            self.release.wait(10)
            return [batch.SampleResult("a", ok=True)]
        self.patch(window.dbsubmissionpipeline, "submit_batch", held)
        self.select("a")
        self.fill()
        self.ui.submitSamples()
        self.wait_until(self.started.is_set)

    def finish(self):
        self.release.set()
        self.wait_until(lambda: self.dialogs)

    def test_the_15_inputs_are_disabled_and_submit_says_running(self):
        self.assertEqual(self.inputs(), dict.fromkeys(INPUTS, False))
        self.assertEqual(self.ui.pushButton_6.text(), "Running…")
        self.finish()

    def test_closing_is_refused_with_enas_message_until_it_finishes(self):
        self.form.show()
        self.assertFalse(self.form.close())
        self.assertTrue(self.form.isVisible())
        self.assertEqual(len(self.dialogs), 1)
        icon, _, text, _ = self.dialogs[0]
        self.assertEqual(icon, window.QMessageBox.Information)
        self.assertTrue(text.startswith(window.qtbatch.CLOSE_REFUSED))
        # #173: the table is kept up to date as the batch runs; it was written only at the end.
        self.assertIn("Anything already sent to ENA (a new project, samples, reads) stays there. If you stop it "
                      "now, accessionNumbersTable.txt in the output folder lists the accessions so far (a sample "
                      "stopped during its upload has only its sample accession), and a new project's accession "
                      "is in projectReceipt.", text)
        self.release.set()
        self.wait_until(lambda: len(self.dialogs) == 2)
        self.assertTrue(self.form.close())

    def test_the_inputs_come_back_when_it_finishes(self):
        self.finish()
        self.assertEqual(self.inputs(), dict.fromkeys(INPUTS, True))
        self.assertEqual(self.ui.pushButton_6.text(), "Submit")
        self.assertEqual(self.dialogs[0][:2], (window.QMessageBox.Information, "ENA submission finished"))


class APipelineCrash(WindowTestCase):
    """#142: an exception escaping the pipeline is a bug; the window says so, with the password hidden."""

    def test_it_is_reported_without_the_password_and_the_window_can_be_used_again(self):
        def broken(pairs, settings, log=print, on_sample=None):
            log("first sample done")
            raise RuntimeError("login refused for Webin-1/" + settings.password)
        self.patch(window.dbsubmissionpipeline, "submit_batch", broken)
        self.select("a")
        self.fill()
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.press_submit()

        self.assertEqual([d[:3] for d in self.dialogs], [(
            window.QMessageBox.Critical, "ENA submission stopped",
            "ENA submission stopped unexpectedly. Samples that had finished keep their results; see the log "
            "for details.")])
        log = self.ui.logArea.toPlainText()
        for where in (log, printed.getvalue(), " ".join(" ".join(map(str, d)) for d in self.dialogs)):
            self.assertNotIn(PASSWORD, where)
        for where in (log, printed.getvalue()):
            self.assertIn("first sample done", where)
            self.assertIn("ENA submission stopped: RuntimeError: login refused for Webin-1/<hidden>", where)
            self.assertIn("Traceback (most recent call last)", where)
        self.assertEqual(self.inputs(), dict.fromkeys(INPUTS, True))
        self.assertEqual(self.ui.pushButton_6.text(), "Submit")


@unittest.skipUnless(window is not None, "dbsubmissionQt not importable: %s" % _IMPORT_ERR)
class CtrlCInTheTerminal(unittest.TestCase):
    """#142: the window can't be closed mid-batch, so Ctrl-C in the terminal must still end GRACy."""

    def test_it_ends_the_module(self):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from test_module_scaling import open_window
        self.assertTrue(open_window("dbsubmission/dbsubmissionQt.py")["ctrl_c_ends_it"])


class TheWindowRunsNoPipelineItself(unittest.TestCase):
    """Source-level: the steps live in utils now, and the accessions aren't kept on the class."""

    def test_no_tool_runs_in_the_window(self):
        with open(WINDOW) as fh:
            src = fh.read()
        for needle in ("runner.run(", "ToolRunner", "webin-cli", "curl", "def createNewProject", "def createNewSample",
                       "def getPrefix", "sampleAccession", "runAccession", "experimentAccession", "repaint()"):
            self.assertNotIn(needle, src)


if __name__ == "__main__":
    unittest.main()
