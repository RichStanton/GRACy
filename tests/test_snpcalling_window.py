"""The SNP calling window is a thin layer over the headless pipeline (#135, ADR-0007), and runs it
off the GUI thread (#140, as #126 does for assembly).

Driven offscreen with `call_snps_batch` replaced by fakes, which run on the window's worker thread.
Needs PyQt5 (the app env, src/condaApp); skipped where it isn't installed.
"""

import dataclasses
import importlib.util
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINDOW = os.path.join(REPO, "src", "scripts", "snpCalling", "snpCallingQt.py")
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import batch  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import heldbatch  # noqa: E402
from outputfolder import ChoosingTheOutputFolder  # noqa: E402
from selectingfiles import SelectingFiles  # noqa: E402


def _load():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("snpCallingQt_window", WINDOW)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


try:
    window = _load()
    _IMPORT_ERR = None
except Exception as exc:  # PyQt5 absent outside the app env (src/condaApp)
    window, _IMPORT_ERR = None, exc


INPUTS = ("runButton", "inputFileButton", "numThreadsCombo", "baseQualityCombo", "deduplicationCombo",
          "genomeFileEntry", "cdsFileEntry", "annotationFileEntry", "outputFolderEntry", "genomeFileButton",
          "cdsFileButton", "annotationFileButton", "outputFolderButton")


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

        self.calls, self.results = [], []

        def fake(pairs, settings, log=print, on_sample=None):
            self.calls.append((pairs, settings))
            for pair in pairs:
                on_sample(pair)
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

    def wait_until(self, condition, timeout=10):
        """Run the GUI's event loop until `condition()` holds; fail after `timeout` seconds."""
        end = time.monotonic() + timeout
        while not condition():
            if time.monotonic() > end:
                self.fail("timed out waiting")
            self.app.processEvents()
            time.sleep(0.005)

    def press_run(self):
        """Press Run; if a batch started, wait for its end-of-batch dialog."""
        before = len(self.dialogs)
        self.ui.runTool()
        if self.ui.batch is not None and self.ui.batch.running:
            self.wait_until(lambda: len(self.dialogs) > before)

    def inputs(self):
        return {name: getattr(self.ui, name).isEnabled() for name in INPUTS}

    def fill(self):
        self.ui.genomeFileEntry.setText("/ref/genome.fasta")
        self.ui.annotationFileEntry.setText("/ref/genome.gff")
        self.ui.cdsFileEntry.setText("/ref/cds.fasta")
        self.ui.outputFolderEntry.setText("results")


class ChoosingTheReads(SelectingFiles, WindowTestCase):
    """#145: the chosen files are paired by name; any file that can't be paired refuses the selection."""
    window = window


class TheOutputFolder(ChoosingTheOutputFolder, WindowTestCase):
    """#150: no folder chosen is caught before the run; a cancelled dialog keeps the folder."""
    window = window
    FOLDER_METHOD = "selectOuputFolder"

    def pick_inputs(self):
        self.select("a")
        self.ui.genomeFileEntry.setText("/ref/genome.fasta")
        self.ui.annotationFileEntry.setText("/ref/genome.gff")
        self.ui.cdsFileEntry.setText("/ref/cds.fasta")

    def press_run_button(self):
        self.press_run()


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
                self.press_run()
                self.assertEqual(len(self.calls), 1)
                pairs, settings = self.calls[0]
                self.assertEqual(pairs, [("/r/b_1.fastq", "/r/b_2.fastq"), ("/r/a_1.fastq", "/r/a_2.fastq")])
                # the scratch folder is the batch's own (ItsOwnScratchFolder)
                self.assertEqual(dataclasses.replace(settings, scratch_dir=None), window.snpcallingpipeline.RunSettings(
                    threads=4, base_quality=20, deduplication=expected, reference_fasta="/ref/genome.fasta",
                    annotation_gff="/ref/genome.gff", cds_fasta="/ref/cds.fasta", batch_dir="results",
                    installation_directory=REPO + "/", scratch_dir=None))

    def test_a_missing_input_shows_the_first_problem_and_runs_nothing(self):
        self.select("a")
        self.fill()
        self.ui.annotationFileEntry.setText("")
        self.ui.cdsFileEntry.setText("")
        self.press_run()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.dialogs, [(window.QMessageBox.Warning, "Warning", "An annotation file should be provided",
                                         "You should open the gff formatted annotation file of the genome you are "
                                         "working on")])

    def test_the_output_folder_is_checked_first(self):
        # The entry starts empty, which isn't caught (#150); its check is for this text. With nothing
        # else filled in either, the output folder's problem is the one shown.
        self.ui.outputFolderEntry.setText("")
        self.press_run()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.dialogs[0][2], "An output folder should be selected.")

    def finished(self, results):
        self.results = results
        self.select("a")
        self.fill()
        self.press_run()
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

    def test_a_bad_input_starts_no_batch(self):
        self.press_run()
        self.assertIsNone(self.ui.batch)
        self.assertEqual(self.inputs(), dict.fromkeys(INPUTS, True))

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
            self.press_run()
        self.assertIn("*  Calling SNPs with lofreq", self.ui.logArea.toPlainText())
        self.assertIn("*  Calling SNPs with lofreq", printed.getvalue())   # and on the terminal (#135 decision 5, #170)


class ItsOwnScratchFolder(WindowTestCase):
    """#341: the window passed the folder GRACy was started from as the scratch folder, so a failed
    sample's temp folder was left there, and two batches could mix their files. Each batch gets a fresh
    one inside the output folder instead, removed when the batch ends, as the other windows do (#144)."""

    def setUp(self):
        super().setUp()
        with open("mine.txt", "w") as f:   # the user's file where GRACy started
            f.write("mine")
        self.seen = []

    def call(self, then=None):
        def fake(pairs, settings, log=print, on_sample=None):
            scratch = settings.scratch_dir
            self.seen.append((scratch, os.path.isdir(scratch), os.listdir(scratch)))
            os.mkdir(os.path.join(scratch, "sample_tempFolder"))   # a failed sample's, left behind
            if then:
                then()
            return [batch.SampleResult("a", ok=False, stage="SNP calling", reason="bad", marker="/o/a_FAILED")]
        self.patch(window.snpcallingpipeline, "call_snps_batch", fake)
        self.select("a")
        self.fill()
        self.press_run()
        self.assertEqual(len(self.seen), 1)
        return self.seen[0][0]

    def assert_start_folder_untouched(self):
        self.assertEqual(sorted(os.listdir(self.dir)), ["mine.txt", "results"])
        with open(os.path.join(self.dir, "mine.txt")) as f:
            self.assertEqual(f.read(), "mine")

    def test_it_is_a_fresh_folder_inside_the_output_folder(self):
        scratch = self.call()
        _, existed, contents = self.seen[0]
        self.assertTrue(existed)
        self.assertEqual(contents, [])
        self.assertTrue(os.path.isabs(scratch))
        self.assertEqual(os.path.dirname(scratch), os.path.join(os.path.realpath(self.dir), "results"))
        self.assertTrue(os.path.basename(scratch).startswith(".scratch_snpcalling_"))

    def test_it_is_gone_when_the_batch_finishes_and_the_start_folder_is_untouched(self):
        scratch = self.call()
        self.assertEqual(self.dialogs[0][1], "SNP calling finished")
        self.assertFalse(os.path.exists(scratch))
        self.assertEqual(os.listdir(os.path.join(self.dir, "results")), [])
        self.assert_start_folder_untouched()

    def test_it_is_gone_after_a_crash_too(self):
        def boom():
            raise RuntimeError("boom")
        scratch = self.call(then=boom)
        self.assertEqual(self.dialogs[0][1], "SNP calling stopped")
        self.assertFalse(os.path.exists(scratch))
        self.assert_start_folder_untouched()


class TheWindowStaysResponsive(WindowTestCase):
    """#140: the batch runs off the GUI thread, so the window repaints and answers while it runs."""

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
        self.patch(window.snpcallingpipeline, "call_snps_batch", slow)
        self.select("a")
        self.fill()
        self.press_run()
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
                name = os.path.basename(pair[0])[:-len("_1.fastq")]
                for i in range(200):
                    log("%s line %d" % (name, i))
            return [batch.SampleResult("b", ok=True), batch.SampleResult("a", ok=True)]
        self.patch(window.snpcallingpipeline, "call_snps_batch", chatty)
        self.select("b", "a")
        self.fill()
        seen.clear()
        self.press_run()

        logged = [text for kind, text in seen if kind == "log"]
        self.assertEqual(logged, ["%s line %d" % (p, i) for p in "ba" for i in range(200)])
        # refreshTextArea rebuilds the list a line at a time: only whole lists count
        marks = [text for kind, text in seen if kind == "pair" and "<---" in text and text.count("\n") == 1]
        self.assertEqual(marks[0], "b  <--- \na")
        self.assertEqual(marks[-1], "b\na  <--- ")
        self.assertLess(seen.index(("pair", "b  <--- \na")), seen.index(("log", "b line 0")))
        self.assertGreater(seen.index(("pair", "b\na  <--- ")), seen.index(("log", "b line 199")))
        self.assertLess(seen.index(("pair", "b\na  <--- ")), seen.index(("log", "a line 0")))


class DuringABatch(WindowTestCase):
    """#140: a batch that waits, on its own thread, until the test lets it finish."""

    def setUp(self):
        super().setUp()
        self.started, self.release = threading.Event(), threading.Event()
        self.addCleanup(heldbatch.release_and_wait, self)   # #207: the batch ends while the window exists

        def held(pairs, settings, log=print, on_sample=None):
            self.started.set()
            self.release.wait(10)
            return [batch.SampleResult("a", ok=True)]
        self.patch(window.snpcallingpipeline, "call_snps_batch", held)
        self.select("a")
        self.fill()
        self.ui.runTool()
        self.wait_until(self.started.is_set)

    def finish(self):
        self.release.set()
        self.wait_until(lambda: self.dialogs)

    def test_all_13_inputs_are_disabled_and_run_says_running(self):
        self.assertEqual(self.inputs(), dict.fromkeys(INPUTS, False))
        self.assertEqual(self.ui.runButton.text(), "Running…")
        self.finish()

    def test_closing_is_refused_until_it_finishes(self):
        self.form.show()
        self.assertFalse(self.form.close())
        self.assertTrue(self.form.isVisible())
        self.assertEqual(len(self.dialogs), 1)
        self.assertEqual((self.dialogs[0][0], self.dialogs[0][2]),
                         (window.QMessageBox.Information, window.qtbatch.CLOSE_REFUSED))
        self.release.set()
        self.wait_until(lambda: len(self.dialogs) == 2)
        self.assertTrue(self.form.close())

    def test_the_inputs_come_back_when_it_finishes(self):
        self.finish()
        self.assertEqual(self.inputs(), dict.fromkeys(INPUTS, True))
        self.assertEqual(self.ui.runButton.text(), "Run")
        self.assertEqual(self.dialogs[0][:2], (window.QMessageBox.Information, "SNP calling finished"))


class APipelineCrash(WindowTestCase):
    """#140: an exception escaping the pipeline is a bug; the window says so instead of hanging."""

    def test_it_is_reported_and_the_window_can_be_used_again(self):
        def broken(pairs, settings, log=print, on_sample=None):
            log("first sample done")
            raise RuntimeError("boom")
        self.patch(window.snpcallingpipeline, "call_snps_batch", broken)
        self.select("a")
        self.fill()
        import contextlib, io
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.press_run()

        self.assertEqual([d[:3] for d in self.dialogs], [(
            window.QMessageBox.Critical, "SNP calling stopped",
            "SNP calling stopped unexpectedly. Samples that had finished keep their results; see the log "
            "for details.")])
        for where in (self.ui.logArea.toPlainText(), printed.getvalue()):   # the log and the terminal
            self.assertIn("first sample done", where)
            self.assertIn("SNP calling stopped: RuntimeError: boom", where)
            self.assertIn("Traceback (most recent call last)", where)
        self.assertEqual(self.inputs(), dict.fromkeys(INPUTS, True))
        self.assertEqual(self.ui.runButton.text(), "Run")


@unittest.skipUnless(window is not None, "snpCallingQt not importable: %s" % _IMPORT_ERR)
class CtrlCInTheTerminal(unittest.TestCase):
    """#140: the window can't be closed mid-batch, so Ctrl-C in the terminal must still end GRACy."""

    def test_it_ends_the_module(self):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from test_module_scaling import open_window
        self.assertTrue(open_window("snpCalling/snpCallingQt.py")["ctrl_c_ends_it"])


class TheWindowRunsNoPipelineItself(unittest.TestCase):
    """Source-level: the steps live in utils now."""

    def test_no_tool_runs_in_the_window(self):
        with open(WINDOW) as fh:
            src = fh.read()
        for needle in ("runner.run(", "ToolRunner", "check_pair(", "align_pe(", "bowtie2_index", "lofreq",
                       "def processSample", "def getPrefix", "def listFiles", "repaint()"):
            self.assertNotIn(needle, src)


if __name__ == "__main__":
    unittest.main()
