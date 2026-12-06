"""The reads filtering window is a thin layer over the headless pipeline (#133, ADR-0007).

Driven offscreen with `filter_batch` replaced by a recorder. Needs PyQt5 (the bundled env); skipped
where it isn't installed, as in CI.
"""

import importlib.util
import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINDOW = os.path.join(REPO, "src", "scripts", "readsFiltering", "readsFilteringQt.py")
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import batch  # noqa: E402


def _load():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("readsFilteringQt_window", WINDOW)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


try:
    window = _load()
    _IMPORT_ERR = None
except Exception as exc:  # PyQt5 absent outside the bundled env (CI)
    window, _IMPORT_ERR = None, exc


@unittest.skipUnless(window is not None, "readsFilteringQt not importable: %s" % _IMPORT_ERR)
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
        exec_ = window.QMessageBox.exec_
        window.QMessageBox.exec_ = record
        self.addCleanup(setattr, window.QMessageBox, "exec_", exec_)

        self.calls = []
        self.results = []
        self.during = None

        def fake(pairs, settings, log=print, on_sample=None):
            self.calls.append((pairs, settings))
            for pair in pairs:
                on_sample(pair)
                if self.during:
                    self.during()
            return list(self.results)
        real = window.readsfilteringpipeline.filter_batch
        window.readsfilteringpipeline.filter_batch = fake
        self.addCleanup(setattr, window.readsfilteringpipeline, "filter_batch", real)

        self.app = window.QtWidgets.QApplication.instance() or window.QtWidgets.QApplication([])
        self.form = window.QtWidgets.QWidget()
        self.ui = window.Ui_Form()
        self.ui.setupUi(self.form, REPO + "/")

    def select(self, *prefixes):
        """What the file dialog does when the pairs are picked."""
        self.ui.onlyfiles = [("/r/%s_1.fastq" % p, "/r/%s_2.fastq" % p) for p in prefixes]
        for p in prefixes:
            self.ui.selectedFilesArea.append(p)

    def press_run(self):
        self.ui.runTool(REPO + "/")


class TheWindowDelegates(WindowTestCase):

    def test_the_run_settings_come_from_the_widgets(self):
        self.select("a", "b")
        ui = self.ui
        ui.outputFolderEntry.setText("results")
        ui.numThreadsCombo.setCurrentText("6")
        ui.humanReadsRemovalCheckbox.setChecked(True)
        ui.adaptersTrimmingCheckbox.setChecked(True)
        ui.readsDeduplicationCheckbox.setChecked(False)
        ui.merlinReferenceAlignmentCheckbox.setChecked(True)
        ui.sampleNameRecodingCheckbox.setChecked(True)
        ui.adapter1Entry.setText("AGATCGGAAGAGC")
        ui.adapter2Entry.setText("")
        ui.bowtieIndexEntry.setText("/idx/human.rev.1.bt2")
        ui.recodingFileEntry.setText("/t/codes.txt")
        self.press_run()

        self.assertEqual(len(self.calls), 1)
        pairs, settings = self.calls[0]
        self.assertEqual(pairs, [("/r/a_1.fastq", "/r/a_2.fastq"), ("/r/b_1.fastq", "/r/b_2.fastq")])
        self.assertEqual(settings, window.readsfilteringpipeline.RunSettings(
            threads=6, batch_dir="results", host_removal=True, name_recoding=True, trimming=True,
            deduplication=False, merlin_alignment=True, installation_directory=REPO + "/",
            scratch_dir=self.dir, adapter1="AGATCGGAAGAGC", adapter2="",
            bowtie_index="/idx/human.rev.1.bt2", recoding_file="/t/codes.txt"))

    def test_a_bad_input_shows_the_first_problem_and_runs_nothing(self):
        self.select("a")
        self.ui.humanReadsRemovalCheckbox.setChecked(True)   # and no index, and no output folder
        self.press_run()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.dialogs, [(window.QMessageBox.Warning, "Warning", "An output folder should be selected.",
                                         "You should open the folder where all the produced output files will be saved")])

    def test_no_files_selected(self):
        self.ui.outputFolderEntry.setText("results")
        self.press_run()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.dialogs[0][2], "No fastq files has been selected.")

    def finished(self, results):
        self.results = results
        self.select("a")
        self.ui.outputFolderEntry.setText("results")
        self.press_run()
        self.assertEqual(len(self.dialogs), 1)
        icon, title, text, _ = self.dialogs[0]
        self.assertEqual(title, "Reads filtering finished")
        self.assertEqual(text, batch.format_summary(results))
        return icon

    def test_a_clean_batch_is_information(self):
        self.assertEqual(self.finished([batch.SampleResult("a", ok=True)]), window.QMessageBox.Information)

    def test_a_failed_sample_makes_it_a_warning(self):
        failed = batch.SampleResult("a", ok=False, stage="input check", reason="bad reads", marker="/o/a_FAILED")
        self.assertEqual(self.finished([failed]), window.QMessageBox.Warning)

    def test_the_current_sample_is_highlighted(self):
        seen = []
        self.during = lambda: seen.append(self.ui.selectedFilesArea.toPlainText())
        self.select("a", "b")
        self.ui.outputFolderEntry.setText("results")
        self.press_run()
        self.assertEqual(seen, ["a  <--- \nb", "a\nb  <--- "])


class TheWindowRunsNoPipelineItself(unittest.TestCase):
    """Source-level: the steps live in the pipeline module now."""

    def test_no_tool_runs_in_the_window(self):
        with open(WINDOW) as fh:
            src = fh.read()
        for needle in ("runner.run(", "ToolRunner", "check_pair(", "align_pe(", "plt.", "savefig",
                       "def plotCoveragePlot", "def getPrefix", "summaryTable"):
            self.assertNotIn(needle, src)


if __name__ == "__main__":
    unittest.main()
