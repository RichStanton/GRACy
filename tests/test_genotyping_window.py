"""The genotyping window is a thin layer over the headless pipeline (#134, ADR-0007).

Driven offscreen with `genotype_batch` and `plot_genotypes` replaced by recorders. Needs PyQt5 (the
bundled env); skipped where it isn't installed, as in CI.
"""

import importlib.util
import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINDOW = os.path.join(REPO, "src", "scripts", "genotyping", "genotypingQt.py")
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import batch  # noqa: E402


def _load():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("genotypingQt_window", WINDOW)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


try:
    window = _load()
    _IMPORT_ERR = None
except Exception as exc:  # PyQt5 absent outside the bundled env (CI)
    window, _IMPORT_ERR = None, exc


@unittest.skipUnless(window is not None, "genotypingQt not importable: %s" % _IMPORT_ERR)
class WindowTestCase(unittest.TestCase):
    """A window whose dialogs are recorded, not shown, and whose pipeline and plot are recorders."""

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

        self.calls, self.results, self.during, self.plots = [], [], None, []

        def fake(pairs, settings, log=print, on_sample=None):
            self.calls.append((pairs, settings))
            for pair in sorted(pairs):
                on_sample(pair)
                if self.during:
                    self.during()
            return list(self.results)
        self.patch(window.genotypingpipeline, "genotype_batch", fake)
        self.patch(window.genotypeplot, "plot_genotypes", lambda cards, path: self.plots.append((cards, path)))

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
        self.ui.onlyfiles = [("/r/%s_1.fastq" % p, "/r/%s_2.fastq" % p) for p in prefixes]
        for p in prefixes:
            self.ui.selectedFilesArea.append(p)

    def press_genotype(self):
        self.ui.runGenotyping()


class TheWindowDelegates(WindowTestCase):

    def test_the_run_settings_come_from_the_fields_typed(self):
        self.select("b", "a")
        ui = self.ui
        ui.outputFolderEntry.setText("results")
        ui.dbEntry.setText("otherDB.txt")
        ui.minimumReadsEntry.setText("12")
        ui.detectionThresholdEntry.setText("0.05")
        self.press_genotype()

        self.assertEqual(len(self.calls), 1)
        pairs, settings = self.calls[0]
        self.assertEqual(pairs, [("/r/b_1.fastq", "/r/b_2.fastq"), ("/r/a_1.fastq", "/r/a_2.fastq")])
        self.assertEqual(settings, window.genotypingpipeline.RunSettings(
            batch_dir="results", db_file=REPO + "/src/scripts/genotyping/kmerDB/otherDB.txt", min_reads=12,
            detection_threshold=0.05, installation_directory=REPO + "/", scratch_dir=self.dir))

    def test_a_bad_number_shows_its_dialog_and_runs_nothing(self):
        for entry, value, text in (
                ("numThreadsEntry", "eight", "Number of threads must be a whole number"),
                ("minimumReadsEntry", "1.5", "Minimum number of reads must be a whole number"),
                ("detectionThresholdEntry", "2%", "Minimum genotype frequency must be a number")):
            with self.subTest(entry=entry):
                self.setUp()
                self.select("a")
                self.ui.outputFolderEntry.setText("results")
                getattr(self.ui, entry).setText(value)
                self.press_genotype()
                self.assertEqual(self.calls, [])
                self.assertEqual(len(self.dialogs), 1)
                self.assertEqual(self.dialogs[0][:3], (window.QMessageBox.Warning, "Warning", text))
                self.assertIn(repr(value), self.dialogs[0][3])

    def test_a_bad_input_shows_the_first_problem_and_runs_nothing(self):
        self.ui.outputFolderEntry.setText("")
        self.ui.dbEntry.setText("")
        self.press_genotype()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.dialogs, [(window.QMessageBox.Warning, "Warning", "No fastq files has been selected.",
                                         "You should select at least one paired end reads dataset.\n ")])

    def finished(self, results):
        self.results = results
        self.select("a")
        self.ui.outputFolderEntry.setText("results")
        self.press_genotype()
        self.assertEqual(len(self.dialogs), 1)
        icon, title, text, _ = self.dialogs[0]
        self.assertEqual(title, "Genotyping finished")
        self.assertEqual(text, batch.format_summary(results))
        return icon

    def test_a_clean_batch_is_information(self):
        self.assertEqual(self.finished([batch.SampleResult("a", ok=True)]), window.QMessageBox.Information)

    def test_a_failed_sample_makes_it_a_warning(self):
        failed = batch.SampleResult("a", ok=False, stage="input check", reason="bad", marker="/o/a_1_FAILED")
        self.assertEqual(self.finished([failed]), window.QMessageBox.Warning)

    def test_the_current_sample_is_highlighted(self):
        seen = []
        self.during = lambda: seen.append(self.ui.selectedFilesArea.toPlainText())
        self.select("b", "a")
        self.ui.outputFolderEntry.setText("results")
        self.press_genotype()
        self.assertEqual(seen, ["b\na  <--- ", "b  <--- \na"])


class Plot(WindowTestCase):

    def test_plot_draws_the_chosen_id_cards_into_the_output_folder(self):
        out = os.path.join(self.dir, "out")
        self.ui.outputFolderEntry.setText(out)
        cards = ["/o/a_1_IDCard.txt", "/o/b_1_IDCard.txt"]
        self.patch(window.QFileDialog, "getOpenFileNames", staticmethod(lambda *a, **k: (cards, "")))
        self.patch(window.QInputDialog, "getText", staticmethod(lambda *a, **k: ("rings", True)))
        self.ui.plotGenotypes()
        self.assertEqual(self.plots, [(cards, out + "/rings.png")])
        self.assertTrue(os.path.isdir(out))
        self.assertEqual(self.ui.logArea.toPlainText(), "Preparing plot....\nPlot ready!\n")

    def test_plot_needs_an_output_folder(self):
        self.ui.outputFolderEntry.setText("")
        self.ui.plotGenotypes()
        self.assertEqual(self.plots, [])
        self.assertEqual(self.dialogs[0][2], "An output folder should be selected.")


class TheWindowRunsNoPipelineItself(unittest.TestCase):
    """Source-level: the steps and the drawing live in utils now."""

    def test_no_tool_runs_and_nothing_is_drawn_in_the_window(self):
        with open(WINDOW) as fh:
            src = fh.read()
        for needle in ("runner.run(", "ToolRunner", "check_pair(", "align_pe(", "jellyfish", "plt.", "savefig",
                       "matplotlib", "def getPrefix", "def collectKmers", "orderedHyperLoci"):
            self.assertNotIn(needle, src)


if __name__ == "__main__":
    unittest.main()
