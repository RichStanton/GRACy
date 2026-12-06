"""The SNP calling window is a thin layer over the headless pipeline (#135, ADR-0007).

Driven offscreen with `call_snps_batch` replaced by a recorder. Needs PyQt5 (the bundled env);
skipped where it isn't installed, as in CI.
"""

import importlib.util
import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINDOW = os.path.join(REPO, "src", "scripts", "snpCalling", "snpCallingQt.py")
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import batch  # noqa: E402


def _load():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("snpCallingQt_window", WINDOW)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


try:
    window = _load()
    _IMPORT_ERR = None
except Exception as exc:  # PyQt5 absent outside the bundled env (CI)
    window, _IMPORT_ERR = None, exc


@unittest.skipUnless(window is not None, "snpCallingQt not importable: %s" % _IMPORT_ERR)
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

        def fake(pairs, settings, log=print, on_sample=None):
            self.calls.append((pairs, settings))
            for pair in pairs:
                on_sample(pair)
                if self.during:
                    self.during()
            return list(self.results)
        self.patch(window.snpcallingpipeline, "call_snps_batch", fake)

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

    def fill(self):
        self.ui.genomeFileEntry.setText("/ref/genome.fasta")
        self.ui.annotationFileEntry.setText("/ref/genome.gff")
        self.ui.cdsFileEntry.setText("/ref/cds.fasta")
        self.ui.outputFolderEntry.setText("results")


class TheWindowDelegates(WindowTestCase):

    def test_the_run_settings_come_from_the_fields(self):
        self.select("b", "a")
        self.fill()
        self.ui.numThreadsCombo.setCurrentText("4")
        self.ui.baseQualityCombo.setCurrentText("20")
        for dedup, expected in (("Yes", True), ("No", False)):
            with self.subTest(dedup=dedup):
                self.calls.clear()
                self.ui.deduplicationCombo.setCurrentText(dedup)
                self.ui.runTool()
                self.assertEqual(len(self.calls), 1)
                pairs, settings = self.calls[0]
                self.assertEqual(pairs, [("/r/b_1.fastq", "/r/b_2.fastq"), ("/r/a_1.fastq", "/r/a_2.fastq")])
                self.assertEqual(settings, window.snpcallingpipeline.RunSettings(
                    threads=4, base_quality=20, deduplication=expected, reference_fasta="/ref/genome.fasta",
                    annotation_gff="/ref/genome.gff", cds_fasta="/ref/cds.fasta", batch_dir="results",
                    installation_directory=REPO + "/", scratch_dir=self.dir))

    def test_a_missing_input_shows_the_first_problem_and_runs_nothing(self):
        self.select("a")
        self.fill()
        self.ui.annotationFileEntry.setText("")
        self.ui.cdsFileEntry.setText("")
        self.ui.runTool()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.dialogs, [(window.QMessageBox.Warning, "Warning", "An annotation file should be provided",
                                         "You should open the gff formatted annotation file of the genome you are "
                                         "working on")])

    def test_the_output_folder_is_checked_first(self):
        # The entry starts empty, which isn't caught (#150); its check is for this text. With nothing
        # else filled in either, the output folder's problem is the one shown.
        self.ui.outputFolderEntry.setText("No folder selected")
        self.ui.runTool()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.dialogs[0][2], "An output folder should be selected.")

    def finished(self, results):
        self.results = results
        self.select("a")
        self.fill()
        self.ui.runTool()
        self.assertEqual(len(self.dialogs), 1)
        icon, title, text, _ = self.dialogs[0]
        self.assertEqual(title, "SNP calling finished")
        self.assertEqual(text, batch.format_summary(results))
        return icon

    def test_a_clean_batch_is_information(self):
        self.assertEqual(self.finished([batch.SampleResult("a", ok=True)]), window.QMessageBox.Information)

    def test_a_failed_sample_makes_it_a_warning(self):
        failed = batch.SampleResult("a", ok=False, stage="input check", reason="bad", marker="/o/a_FAILED")
        self.assertEqual(self.finished([failed]), window.QMessageBox.Warning)

    def test_the_current_sample_is_highlighted(self):
        seen = []
        self.during = lambda: seen.append(self.ui.selectedFilesArea.toPlainText())
        self.select("b", "a")
        self.fill()
        self.ui.runTool()
        self.assertEqual(seen, ["b  <--- \na", "b\na  <--- "])

    def test_log_lines_reach_the_log_area(self):
        def fake(pairs, settings, log=print, on_sample=None):
            log("*  Calling SNPs with lofreq")
            return []
        self.patch(window.snpcallingpipeline, "call_snps_batch", fake)
        self.select("a")
        self.fill()
        import contextlib, io
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.ui.runTool()
        self.assertIn("*  Calling SNPs with lofreq", self.ui.logArea.toPlainText())
        self.assertIn("*  Calling SNPs with lofreq", printed.getvalue())   # and on the terminal (#135 decision 5, #170)


class TheWindowRunsNoPipelineItself(unittest.TestCase):
    """Source-level: the steps live in utils now."""

    def test_no_tool_runs_in_the_window(self):
        with open(WINDOW) as fh:
            src = fh.read()
        for needle in ("runner.run(", "ToolRunner", "check_pair(", "align_pe(", "bowtie2_index", "lofreq",
                       "def processSample", "def getPrefix", "def listFiles"):
            self.assertNotIn(needle, src)


if __name__ == "__main__":
    unittest.main()
