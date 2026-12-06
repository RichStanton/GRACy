"""The annotation window is a thin layer over the headless pipeline (#136, ADR-0007).

Driven offscreen with `annotate_batch` replaced by a recorder. Needs PyQt5 (the bundled env);
skipped where it isn't installed, as in CI.
"""

import importlib.util
import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINDOW = os.path.join(REPO, "src", "scripts", "annotation", "annotationQt.py")
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import batch  # noqa: E402


def _load():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("annotationQt_window", WINDOW)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


try:
    window = _load()
    _IMPORT_ERR = None
except Exception as exc:  # PyQt5 absent outside the bundled env (CI)
    window, _IMPORT_ERR = None, exc


@unittest.skipUnless(window is not None, "annotationQt not importable: %s" % _IMPORT_ERR)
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

        self.calls, self.results, self.during = [], [], None

        def fake(genomes, settings, log=print, on_sample=None):
            self.calls.append((genomes, settings))
            for genome in genomes:
                on_sample(genome)
                if self.during:
                    self.during()
            return list(self.results)
        self.patch(window.annotationpipeline, "annotate_batch", fake)

        self.app = window.QtWidgets.QApplication.instance() or window.QtWidgets.QApplication([])
        self.form = window.QtWidgets.QWidget()
        self.ui = window.Ui_Form()
        self.ui.setupUi(self.form, REPO + "/")

    def patch(self, owner, name, value):
        old = getattr(owner, name)
        setattr(owner, name, value)
        self.addCleanup(setattr, owner, name, old)

    def select(self, *names):
        """What the file dialog does when the genomes are picked."""
        self.ui.confFiles = ["/g/%s" % n for n in names]
        for n in names:
            self.ui.selectedFilesArea.append(n)


class TheWindowDelegates(WindowTestCase):

    def test_the_run_settings_come_from_the_fields(self):
        self.select("b.fasta", "a.fasta")
        self.ui.outputFolderEntry.setText("results")
        self.ui.runAnnotation()
        self.assertEqual(self.calls, [(["/g/b.fasta", "/g/a.fasta"], window.annotationpipeline.RunSettings(
            batch_dir="results", installation_directory=REPO + "/", scratch_dir=self.dir))])

    def test_no_genomes_shows_todays_dialog_and_runs_nothing(self):
        self.ui.outputFolderEntry.setText("No folder selected")   # both problems: the first is shown
        self.ui.runAnnotation()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.dialogs, [(window.QMessageBox.Warning, "Warning", "No genome files has been selected.",
                                         "You should select at least one genome sequence to annotate in fasta "
                                         "format.\n ")])

    def test_no_output_folder_shows_todays_dialog(self):
        self.select("a.fasta")
        self.ui.outputFolderEntry.setText("No folder selected")
        self.ui.runAnnotation()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.dialogs[0][2], "An output folder should be selected.")

    def finished(self, results):
        self.results = results
        self.select("a.fasta")
        self.ui.outputFolderEntry.setText("results")
        self.ui.runAnnotation()
        self.assertEqual(len(self.dialogs), 1)
        icon, title, text, _ = self.dialogs[0]
        self.assertEqual(title, "Annotation finished")
        self.assertEqual(text, batch.format_summary(results))
        return icon

    def test_a_clean_batch_is_information(self):
        self.assertEqual(self.finished([batch.SampleResult("a.fasta", ok=True)]), window.QMessageBox.Information)

    def test_a_failed_genome_makes_it_a_warning(self):
        failed = batch.SampleResult("a.fasta", ok=False, stage="gene models", reason="bad", marker="/o/a.fasta_FAILED")
        self.assertEqual(self.finished([failed]), window.QMessageBox.Warning)

    def test_the_current_genome_is_highlighted(self):
        seen = []
        self.during = lambda: seen.append(self.ui.selectedFilesArea.toPlainText())
        self.select("b.fasta", "a.fasta")
        self.ui.outputFolderEntry.setText("results")
        self.ui.runAnnotation()
        self.assertEqual(seen, ["b.fasta  <---\na.fasta", "b.fasta\na.fasta  <---"])

    def test_log_lines_reach_the_log_area(self):
        def fake(genomes, settings, log=print, on_sample=None):
            log("\n\nAnnotations completed!\n")
            return []
        self.patch(window.annotationpipeline, "annotate_batch", fake)
        self.select("a.fasta")
        self.ui.outputFolderEntry.setText("results")
        import contextlib, io
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.ui.runAnnotation()
        self.assertIn("Annotations completed!", self.ui.logArea.toPlainText())
        self.assertIn("Annotations completed!", printed.getvalue())   # and on the terminal (decision 5)


class TheWindowRunsNoPipelineItself(unittest.TestCase):
    """Source-level: the steps live in utils now."""

    def test_no_tool_runs_in_the_window(self):
        with open(WINDOW) as fh:
            src = fh.read()
        for needle in ("runner.run(", "ToolRunner", "makeblastdb", "exonerate", "SeqIO", "pairwise2",
                       "def annotateGenome", "def reverseComplement", "def checkCDS"):
            self.assertNotIn(needle, src)


if __name__ == "__main__":
    unittest.main()
