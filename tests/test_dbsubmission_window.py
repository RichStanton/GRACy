"""The ENA submission window is a thin layer over the headless pipeline (#137, ADR-0007).

Driven offscreen with `submit_batch` replaced by a recorder. Needs PyQt5 (the bundled env); skipped
where it isn't installed, as in CI.
"""

import importlib.util
import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINDOW = os.path.join(REPO, "src", "scripts", "dbsubmission", "dbsubmissionQt.py")
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import batch  # noqa: E402


def _load():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("dbsubmissionQt_window", WINDOW)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


try:
    window = _load()
    _IMPORT_ERR = None
except Exception as exc:  # PyQt5 absent outside the bundled env (CI)
    window, _IMPORT_ERR = None, exc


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

        self.calls, self.results, self.during, self.raises = [], [], None, None

        def fake(pairs, settings, log=print, on_sample=None):
            self.calls.append((pairs, settings))
            if self.raises:
                raise self.raises
            for pair in pairs:
                on_sample(pair)
                if self.during:
                    self.during()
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
        self.ui.ifolder = "/r"
        for p in prefixes:
            self.ui.selectedFilesArea.append(p)

    def fill(self):
        self.ui.projectInfoEntry.setText("/t/project.tsv")
        self.ui.sampleInfoEntry.setText("/t/samples.tsv")
        self.ui.readsInfoEntry.setText("/t/reads.tsv")
        self.ui.usernameEntry.setText("Webin-1")
        self.ui.passwordEntry.setText("pw")


class TheWindowDelegates(WindowTestCase):

    def test_the_run_settings_come_from_the_fields(self):
        self.select("b", "a")
        self.fill()
        for combo, value in (("testSubmissionCombo", "No"), ("newProjectCombo", "Yes"), ("newSampleCombo", "No")):
            getattr(self.ui, combo).setCurrentText(value)
        self.ui.submitSamples()
        self.assertEqual(len(self.calls), 1)
        pairs, settings = self.calls[0]
        self.assertEqual(pairs, [("/r/b_1.fastq.gz", "/r/b_2.fastq.gz"), ("/r/a_1.fastq.gz", "/r/a_2.fastq.gz")])
        self.assertEqual(settings, window.dbsubmissionpipeline.RunSettings(
            test_submission=False, new_project=True, new_samples=False, project_table="/t/project.tsv",
            sample_table="/t/samples.tsv", reads_table="/t/reads.tsv", username="Webin-1", password="pw",
            batch_dir=self.dir, input_dir="/r", installation_directory=REPO + "/"))

    def test_a_missing_input_shows_the_first_problem_and_runs_nothing(self):
        self.select("a")
        self.fill()
        self.ui.passwordEntry.setText("")
        self.ui.submitSamples()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.dialogs, [(window.QMessageBox.Warning, "Warning", "A valid ENA password was not provided",
                                         "You should insert your ENA username and password (see manual) ")])

    def test_a_stop_shows_todays_dialog_and_log_line(self):
        self.raises = window.dbsubmissionpipeline.SubmissionStopped(
            "The project could not be created: nothing was submitted.\nboom", "See project_logFile.txt …")
        self.select("a")
        self.fill()
        self.ui.submitSamples()
        self.assertEqual(self.dialogs, [(window.QMessageBox.Warning, "ENA submission stopped",
                                         "The project could not be created: nothing was submitted.\nboom",
                                         "See project_logFile.txt …")])
        self.assertIn("The project could not be created", self.ui.logArea.toPlainText())

    def finished(self, results):
        self.results = results
        self.select("a")
        self.fill()
        self.ui.submitSamples()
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

    def test_the_current_sample_is_highlighted(self):
        seen = []
        self.during = lambda: seen.append(self.ui.selectedFilesArea.toPlainText())
        self.select("b", "a")
        self.fill()
        self.ui.submitSamples()
        self.assertEqual(seen, ["b  <--- \na", "b\na  <--- "])

    def test_log_lines_reach_the_log_area_and_the_terminal(self):
        def fake(pairs, settings, log=print, on_sample=None):
            log("Submitting reads for sample a....\n")
            return []
        self.patch(window.dbsubmissionpipeline, "submit_batch", fake)
        self.select("a")
        self.fill()
        import contextlib, io
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.ui.submitSamples()
        self.assertIn("Submitting reads for sample a....", self.ui.logArea.toPlainText())
        self.assertIn("Submitting reads for sample a....", printed.getvalue())


class TheWindowRunsNoPipelineItself(unittest.TestCase):
    """Source-level: the steps live in utils now, and the accessions aren't kept on the class."""

    def test_no_tool_runs_in_the_window(self):
        with open(WINDOW) as fh:
            src = fh.read()
        for needle in ("runner.run(", "ToolRunner", "webin-cli", "curl", "def createNewProject", "def createNewSample",
                       "def getPrefix", "sampleAccession", "runAccession", "experimentAccession"):
            self.assertNotIn(needle, src)


if __name__ == "__main__":
    unittest.main()
