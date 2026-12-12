"""The annotation window is a thin layer over the headless pipeline (#136, ADR-0007), and runs it
off the GUI thread (#141, as #126 does for assembly).

Driven offscreen with `annotate_batch` replaced by fakes, which run on the window's worker thread.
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
WINDOW = os.path.join(REPO, "src", "scripts", "annotation", "annotationQt.py")
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import batch  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import heldbatch  # noqa: E402
from outputfolder import ChoosingTheOutputFolder  # noqa: E402


def _load():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("annotationQt_window", WINDOW)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


try:
    window = _load()
    _IMPORT_ERR = None
except Exception as exc:  # PyQt5 absent outside the app env (src/condaApp)
    window, _IMPORT_ERR = None, exc


INPUTS = ("runButton", "inputFileButton", "outputFolderEntry", "outputFolderButton")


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

        self.calls, self.results = [], []

        def fake(genomes, settings, log=print, on_sample=None):
            self.calls.append((genomes, settings))
            for genome in genomes:
                on_sample(genome)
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
        self.ui.runAnnotation()
        if self.ui.batch is not None and self.ui.batch.running:
            self.wait_until(lambda: len(self.dialogs) > before)

    def inputs(self):
        return {name: getattr(self.ui, name).isEnabled() for name in INPUTS}

    def select(self, *names):
        """What the file dialog does when the genomes are picked."""
        self.ui.genomeFiles = ["/g/%s" % n for n in names]
        for n in names:
            self.ui.selectedFilesArea.append(n)


class TheOutputFolder(ChoosingTheOutputFolder, WindowTestCase):
    """#150: no folder chosen is caught before the run; a cancelled dialog keeps the folder."""
    window = window

    def pick_inputs(self):
        self.select("g.fasta")

    def press_run_button(self):
        self.press_run()


class AFolderTheToolsCantHandle(WindowTestCase):

    def test_nothing_runs_and_nothing_is_written(self):   # #284
        self.select("my genome.fasta")
        folder = os.path.join(self.dir, "my results")
        self.ui.outputFolderEntry.setText(folder)
        self.press_run()
        self.assertEqual(self.calls, [])
        self.assertFalse(os.path.exists(folder))
        self.assertEqual(len(self.dialogs), 1)
        self.assertIn("The output folder's path contains a space", self.dialogs[0][2])


class ChoosingTheGenomes(WindowTestCase):
    """#162: choosing genomes again showed both selections while only the second ran, and a cancelled
    dialog emptied the selection while the list still showed it."""

    def choose(self, *paths):
        """What the file dialog returns: the paths picked, or none when it's cancelled."""
        self.patch(window.QFileDialog, "getOpenFileNames", staticmethod(lambda *a, **k: (list(paths), "")))
        self.ui.selectFiles()

    def shown(self):
        return self.ui.selectedFilesArea.toPlainText().splitlines()

    def run_and_get_genomes(self):
        self.ui.outputFolderEntry.setText("results")
        self.press_run()
        self.assertEqual(len(self.calls), 1, self.dialogs)
        return self.calls[0][0]

    def test_choosing_again_replaces_the_selection(self):
        self.choose("/g/a.fasta", "/g/b.fasta")
        self.choose("/g/c.fasta")
        self.assertEqual(self.shown(), ["c.fasta"])
        self.assertEqual(self.run_and_get_genomes(), ["/g/c.fasta"])

    def test_a_cancelled_dialog_keeps_the_selection(self):
        self.choose("/g/a.fasta", "/g/b.fasta")
        self.choose()
        self.assertEqual(self.shown(), ["a.fasta", "b.fasta"])
        self.assertEqual(self.run_and_get_genomes(), ["/g/a.fasta", "/g/b.fasta"])


class ItsOwnScratchFolder(WindowTestCase):
    """#160: annotation moves everything named <genome file name>* from its scratch folder into the
    output folder, so the window gives each batch a fresh one inside the output folder, never the
    folder GRACy was started from (which may hold the genomes themselves)."""

    def setUp(self):
        super().setUp()
        # The user's files where GRACy started: a genome, and files named after it.
        self.mine = {"a.fasta": ">a\nACGT\n", "a.fasta.bak": "old", "a.fasta_notes.txt": "notes"}
        for name, text in self.mine.items():
            with open(name, "w") as f:
                f.write(text)
        self.seen = []

    def annotate(self, then=None):
        def fake(genomes, settings, log=print, on_sample=None):
            scratch = settings.scratch_dir
            self.seen.append((scratch, os.path.isdir(scratch), os.listdir(scratch)))
            for name in ("a.fasta_annotation.gff", "a.fasta.nsq", "tempFasta.fasta"):
                with open(os.path.join(scratch, name), "w") as f:
                    f.write("x")
            if then:
                then()
            return [batch.SampleResult("a.fasta", ok=True)]
        self.patch(window.annotationpipeline, "annotate_batch", fake)
        self.ui.genomeFiles = [os.path.join(self.dir, "a.fasta")]
        self.ui.outputFolderEntry.setText("results")
        self.press_run()
        self.assertEqual(len(self.seen), 1)
        return self.seen[0][0]

    def assert_start_folder_untouched(self):
        self.assertEqual(sorted(os.listdir(self.dir)), sorted(list(self.mine) + ["results"]))
        for name, text in self.mine.items():
            with open(os.path.join(self.dir, name)) as f:
                self.assertEqual(f.read(), text)

    def test_it_is_a_fresh_folder_inside_the_output_folder(self):
        scratch = self.annotate()
        _, existed, contents = self.seen[0]
        self.assertTrue(existed)
        self.assertEqual(contents, [])
        self.assertTrue(os.path.isabs(scratch))
        self.assertEqual(os.path.dirname(scratch), os.path.join(os.path.realpath(self.dir), "results"))
        self.assertTrue(os.path.basename(scratch).startswith(".scratch_annotation_"))

    def test_it_is_gone_when_the_batch_finishes_and_the_start_folder_is_untouched(self):
        scratch = self.annotate()
        self.assertEqual(self.dialogs[0][1], "Annotation finished")
        self.assertFalse(os.path.exists(scratch))
        self.assertEqual(os.listdir(os.path.join(self.dir, "results")), [])
        self.assert_start_folder_untouched()

    def test_it_is_gone_after_a_crash_too(self):
        def boom():
            raise RuntimeError("boom")
        scratch = self.annotate(then=boom)
        self.assertEqual(self.dialogs[0][1], "Annotation stopped")
        self.assertFalse(os.path.exists(scratch))
        self.assert_start_folder_untouched()


class TheWindowDelegates(WindowTestCase):

    def test_the_run_settings_come_from_the_fields(self):
        self.select("b.fasta", "a.fasta")
        self.ui.outputFolderEntry.setText("results")
        self.press_run()
        self.assertEqual(len(self.calls), 1)
        genomes, settings = self.calls[0]
        self.assertEqual(genomes, ["/g/b.fasta", "/g/a.fasta"])
        # The scratch folder is the batch's own (#160); ItsOwnScratchFolder covers it.
        self.assertEqual(dataclasses.replace(settings, scratch_dir="-"), window.annotationpipeline.RunSettings(
            batch_dir="results", installation_directory=REPO + "/", scratch_dir="-"))

    def test_no_genomes_shows_todays_dialog_and_runs_nothing(self):
        self.ui.outputFolderEntry.setText("")   # both problems: the first is shown
        self.press_run()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.dialogs, [(window.QMessageBox.Warning, "Warning", "No genome files has been selected.",
                                         "You should select at least one genome sequence to annotate in fasta "
                                         "format.\n ")])

    def test_no_output_folder_shows_todays_dialog(self):
        self.select("a.fasta")
        self.ui.outputFolderEntry.setText("")
        self.press_run()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.dialogs[0][2], "An output folder should be selected.")

    def finished(self, results):
        self.results = results
        self.select("a.fasta")
        self.ui.outputFolderEntry.setText("results")
        self.press_run()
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

    def test_a_bad_input_starts_no_batch(self):
        self.press_run()
        self.assertIsNone(self.ui.batch)
        self.assertEqual(self.inputs(), dict.fromkeys(INPUTS, True))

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
            self.press_run()
        self.assertIn("Annotations completed!", self.ui.logArea.toPlainText())
        self.assertIn("Annotations completed!", printed.getvalue())   # and on the terminal (decision 5)


class TheWindowStaysResponsive(WindowTestCase):
    """#141: the batch runs off the GUI thread, so the window repaints and answers while it runs."""

    def test_a_timer_keeps_firing_during_the_batch(self):
        ticks, during = [], []
        timer = window.QtCore.QTimer()
        timer.timeout.connect(lambda: ticks.append(1))
        timer.start(10)
        self.addCleanup(timer.stop)

        def slow(genomes, settings, log=print, on_sample=None):
            start = len(ticks)
            time.sleep(0.5)
            during.append(len(ticks) - start)
            return [batch.SampleResult("a.fasta", ok=True)]
        self.patch(window.annotationpipeline, "annotate_batch", slow)
        self.select("a.fasta")
        self.ui.outputFolderEntry.setText("results")
        self.press_run()
        self.assertGreater(during[0], 5)

    def test_log_lines_and_the_current_sample_arrive_in_order(self):
        seen = []
        self.ui.logArea.textChanged.connect(
            lambda: seen.append(("log", self.ui.logArea.toPlainText().splitlines()[-1])))
        self.ui.selectedFilesArea.textChanged.connect(
            lambda: seen.append(("pair", self.ui.selectedFilesArea.toPlainText())))

        def chatty(genomes, settings, log=print, on_sample=None):
            for genome in genomes:
                on_sample(genome)
                name = os.path.basename(genome)[:-len(".fasta")]
                for i in range(200):
                    log("%s line %d" % (name, i))
            return [batch.SampleResult("b.fasta", ok=True), batch.SampleResult("a.fasta", ok=True)]
        self.patch(window.annotationpipeline, "annotate_batch", chatty)
        self.select("b.fasta", "a.fasta")
        self.ui.outputFolderEntry.setText("results")
        seen.clear()
        self.press_run()

        logged = [text for kind, text in seen if kind == "log"]
        self.assertEqual(logged, ["%s line %d" % (p, i) for p in "ba" for i in range(200)])
        # refreshTextArea rebuilds the list a line at a time: only whole lists count
        marks = [text for kind, text in seen if kind == "pair" and "<---" in text and text.count("\n") == 1]
        first, second = "b.fasta  <---\na.fasta", "b.fasta\na.fasta  <---"
        self.assertEqual((marks[0], marks[-1]), (first, second))
        self.assertLess(seen.index(("pair", first)), seen.index(("log", "b line 0")))
        self.assertGreater(seen.index(("pair", second)), seen.index(("log", "b line 199")))
        self.assertLess(seen.index(("pair", second)), seen.index(("log", "a line 0")))


class DuringABatch(WindowTestCase):
    """#141: a batch that waits, on its own thread, until the test lets it finish."""

    def setUp(self):
        super().setUp()
        self.started, self.release = threading.Event(), threading.Event()
        self.addCleanup(heldbatch.release_and_wait, self)   # #207: the batch ends while the window exists

        def held(genomes, settings, log=print, on_sample=None):
            self.started.set()
            self.release.wait(10)
            return [batch.SampleResult("a.fasta", ok=True)]
        self.patch(window.annotationpipeline, "annotate_batch", held)
        self.select("a.fasta")
        self.ui.outputFolderEntry.setText("results")
        self.ui.runAnnotation()
        self.wait_until(self.started.is_set)

    def finish(self):
        self.release.set()
        self.wait_until(lambda: self.dialogs)

    def test_the_4_inputs_are_disabled_and_run_says_running(self):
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
        self.assertEqual(self.dialogs[0][:2], (window.QMessageBox.Information, "Annotation finished"))


class APipelineCrash(WindowTestCase):
    """#141: an exception escaping the pipeline is a bug; the window says so instead of hanging."""

    def test_it_is_reported_and_the_window_can_be_used_again(self):
        def broken(genomes, settings, log=print, on_sample=None):
            log("first sample done")
            raise RuntimeError("boom")
        self.patch(window.annotationpipeline, "annotate_batch", broken)
        self.select("a.fasta")
        self.ui.outputFolderEntry.setText("results")
        import contextlib, io
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.press_run()

        self.assertEqual([d[:3] for d in self.dialogs], [(
            window.QMessageBox.Critical, "Annotation stopped",
            "Annotation stopped unexpectedly. Samples that had finished keep their results; see the log "
            "for details.")])
        for where in (self.ui.logArea.toPlainText(), printed.getvalue()):   # the log and the terminal
            self.assertIn("first sample done", where)
            self.assertIn("Annotation stopped: RuntimeError: boom", where)
            self.assertIn("Traceback (most recent call last)", where)
        self.assertEqual(self.inputs(), dict.fromkeys(INPUTS, True))
        self.assertEqual(self.ui.runButton.text(), "Run")


@unittest.skipUnless(window is not None, "annotationQt not importable: %s" % _IMPORT_ERR)
class CtrlCInTheTerminal(unittest.TestCase):
    """#141: the window can't be closed mid-batch, so Ctrl-C in the terminal must still end GRACy."""

    def test_it_ends_the_module(self):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from test_module_scaling import open_window
        self.assertTrue(open_window("annotation/annotationQt.py")["ctrl_c_ends_it"])


class TheWindowRunsNoPipelineItself(unittest.TestCase):
    """Source-level: the steps live in utils now."""

    def test_no_tool_runs_in_the_window(self):
        with open(WINDOW) as fh:
            src = fh.read()
        for needle in ("runner.run(", "ToolRunner", "makeblastdb", "exonerate", "SeqIO", "pairwise2",
                       "def annotateGenome", "def reverseComplement", "def checkCDS", "repaint()"):
            self.assertNotIn(needle, src)


if __name__ == "__main__":
    unittest.main()
