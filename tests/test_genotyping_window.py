"""The genotyping window is a thin layer over the headless pipeline (#134, ADR-0007), and runs it
off the GUI thread (#139, as #126 does for assembly).

Driven offscreen with `genotype_batch` and `plot_genotypes` replaced by recorders; the fake batch runs
on the window's worker thread. Needs PyQt5 (the app env, src/condaApp); skipped where it isn't installed.
"""

import contextlib
import dataclasses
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
WINDOW = os.path.join(REPO, "src", "scripts", "genotyping", "genotypingQt.py")
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import batch  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import heldbatch  # noqa: E402
from outputfolder import ChoosingTheOutputFolder  # noqa: E402
from selectingfiles import SelectingFiles  # noqa: E402


def _load():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("genotypingQt_window", WINDOW)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


try:
    window = _load()
    _IMPORT_ERR = None
except Exception as exc:  # PyQt5 absent outside the app env (src/condaApp)
    window, _IMPORT_ERR = None, exc


INPUTS = ("genotypeButton", "plotButton", "inputFileButton", "outputFolderButton", "outputFolderEntry", "dbEntry",
          "dbButton", "numThreadsEntry", "minimumReadsEntry", "minShareEntry")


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

        self.calls, self.results, self.plots = [], [], []

        def fake(pairs, settings, log=print, on_sample=None):
            self.calls.append((pairs, settings))
            for pair in sorted(pairs):
                on_sample(pair)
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

    def wait_until(self, condition, timeout=10):
        """Run the GUI's event loop until `condition()` holds; fail after `timeout` seconds."""
        end = time.monotonic() + timeout
        while not condition():
            if time.monotonic() > end:
                self.fail("timed out waiting")
            self.app.processEvents()
            time.sleep(0.005)

    def press_genotype(self):
        """Press Genotype!; if a batch started, wait for its end-of-batch dialog."""
        before = len(self.dialogs)
        self.ui.runGenotyping()
        if self.ui.batch is not None and self.ui.batch.running:
            self.wait_until(lambda: len(self.dialogs) > before)

    def inputs(self):
        return {name: getattr(self.ui, name).isEnabled() for name in INPUTS}


class ChoosingTheReads(SelectingFiles, WindowTestCase):
    """#145: the chosen files are paired by name; any file that can't be paired refuses the selection."""
    window = window


class TheOutputFolder(ChoosingTheOutputFolder, WindowTestCase):
    """#150: no folder chosen is caught before the run; a cancelled dialog keeps the folder."""
    window = window

    def pick_inputs(self):
        self.select("a")

    def press_run_button(self):
        self.press_genotype()

    def test_plot_without_a_folder_warns_and_draws_nothing(self):
        self.ui.outputFolderEntry.setText("  ")
        # Before the fix the blank entry passes, so the card and name dialogs are answered (not shown).
        self.patch(window.QFileDialog, "getOpenFileNames", staticmethod(lambda *a, **k: (["/o/a_1_IDCard.txt"], "")))
        self.patch(window.QInputDialog, "getText", staticmethod(lambda *a, **k: ("rings", True)))
        self.ui.plotGenotypes()
        self.assertEqual([d[2] for d in self.dialogs], ["An output folder should be selected."])
        self.assertEqual(self.plots, [])
        self.assertEqual(os.listdir("."), [])


class ChoosingTheDatabase(WindowTestCase):
    """#151: "Change DB" opens a file dialog in kmerDB/; a database there shows as its bare name,
    any other as its full path; the run uses what the entry holds."""

    KMER_DB = REPO + "/src/scripts/genotyping/kmerDB/"

    def change_db(self, returned):
        """Press "Change DB"; its file dialog returns `returned` ("" if cancelled)."""
        asked = []

        def dialog(*args, **kwargs):
            asked.append(args)
            return returned, ""
        self.patch(window.QFileDialog, "getOpenFileName", staticmethod(dialog))
        self.ui.dbButton.click()
        return asked

    def genotype(self):
        self.select("a")
        self.ui.outputFolderEntry.setText("results")
        self.press_genotype()
        return self.calls[-1][1].db_file if self.calls else None

    def test_untouched_the_run_uses_the_default_database(self):
        self.assertEqual(self.genotype(), self.KMER_DB + "mainDB_seqs_filtered.txt")

    def test_a_database_in_kmerdb_shows_its_bare_name(self):
        asked = self.change_db(self.KMER_DB + "mainDB_seqs.txt")
        self.assertEqual(len(asked), 1)
        self.assertEqual(os.path.normpath(asked[0][2]), os.path.normpath(self.KMER_DB))   # it opens in kmerDB/
        self.assertEqual(self.ui.dbEntry.text(), "mainDB_seqs.txt")
        self.assertEqual(self.genotype(), self.KMER_DB + "mainDB_seqs.txt")

    def test_a_database_elsewhere_shows_its_full_path_and_the_run_uses_it(self):
        own = os.path.join(self.dir, "myDB.txt")
        with open(own, "w") as fh:
            fh.write("UL73\tG1\tACGTACGTACGTACGTA\n")
        self.change_db(own)
        self.assertEqual(self.ui.dbEntry.text(), own)
        self.assertEqual(self.genotype(), own)

    def test_a_cancelled_dialog_leaves_the_entry(self):
        self.change_db(self.KMER_DB + "mainDB_seqs.txt")
        self.change_db("")
        self.assertEqual(self.ui.dbEntry.text(), "mainDB_seqs.txt")

    def test_a_missing_database_warns_and_runs_nothing(self):
        self.ui.dbEntry.setText("mainDB_typo.txt")
        self.assertIsNone(self.genotype())
        self.assertEqual([d[2] for d in self.dialogs], ["The kmer database file can't be found."])
        self.assertIn(self.KMER_DB + "mainDB_typo.txt", self.dialogs[0][3])


class ItsOwnScratchFolder(WindowTestCase):
    """#152: genotyping deletes every *.jf, counts.txt and null in its scratch folder, so the window
    gives each batch a fresh one inside the output folder, never the folder GRACy was started from."""

    def setUp(self):
        super().setUp()
        self.mine = {"mine.jf": "mine", "counts.txt": "mine too"}   # the user's files where GRACy started
        for name, text in self.mine.items():
            with open(name, "w") as f:
                f.write(text)
        self.seen = []

    def genotype(self, then=None):
        def fake(pairs, settings, log=print, on_sample=None):
            scratch = settings.scratch_dir
            self.seen.append((scratch, os.path.isdir(scratch), os.listdir(scratch)))
            for name in ("a_1_kmerCount.jf", "counts.txt", "a_1_IDCard.txt"):
                with open(os.path.join(scratch, name), "w") as f:
                    f.write("x")
            if then:
                then()
            return [batch.SampleResult("a", ok=True)]
        self.patch(window.genotypingpipeline, "genotype_batch", fake)
        self.select("a")
        self.ui.outputFolderEntry.setText("results")
        self.press_genotype()
        self.assertEqual(len(self.seen), 1)
        return self.seen[0][0]

    def assert_start_folder_untouched(self):
        self.assertEqual(sorted(os.listdir(self.dir)), sorted(list(self.mine) + ["results"]))
        for name, text in self.mine.items():
            with open(os.path.join(self.dir, name)) as f:
                self.assertEqual(f.read(), text)

    def test_it_is_a_fresh_folder_inside_the_output_folder(self):
        scratch = self.genotype()
        _, existed, contents = self.seen[0]
        self.assertTrue(existed)
        self.assertEqual(contents, [])
        self.assertTrue(os.path.isabs(scratch))
        self.assertEqual(os.path.dirname(scratch), os.path.join(os.path.realpath(self.dir), "results"))
        self.assertTrue(os.path.basename(scratch).startswith(".scratch_genotyping_"))

    def test_it_is_gone_when_the_batch_finishes_and_the_start_folder_is_untouched(self):
        scratch = self.genotype()
        self.assertEqual(self.dialogs[0][1], "Genotyping finished")
        self.assertFalse(os.path.exists(scratch))
        self.assertEqual(os.listdir(os.path.join(self.dir, "results")), [])
        self.assert_start_folder_untouched()

    def test_it_is_gone_after_a_crash_too(self):
        def boom():
            raise RuntimeError("boom")
        scratch = self.genotype(then=boom)
        self.assertEqual(self.dialogs[0][1], "Genotyping stopped")
        self.assertFalse(os.path.exists(scratch))
        self.assert_start_folder_untouched()


class ThePicture(WindowTestCase):
    """#294: it was loaded from a path that doesn't exist, and its invisible label lay over the log's
    scrollbar, so clicks there did nothing."""

    def test_it_loads_at_its_full_size(self):
        picture = self.ui.label_7.pixmap()
        self.assertFalse(picture.isNull())
        self.assertEqual(self.ui.label_7.size(), picture.size())

    def test_it_overlaps_nothing_and_is_inside_the_window(self):
        place = self.ui.label_7.geometry()
        self.assertTrue(self.form.rect().contains(place))
        direct = window.QtCore.Qt.FindDirectChildrenOnly
        others = [w for w in self.form.findChildren(window.QtWidgets.QWidget, options=direct) if w is not self.ui.label_7]
        self.assertIn(self.ui.logArea, others)
        self.assertEqual([w.objectName() for w in others if w.geometry().intersects(place)], [])


class TheWindowDelegates(WindowTestCase):

    def test_the_run_settings_come_from_the_fields_typed(self):
        self.select("b", "a")
        ui = self.ui
        ui.outputFolderEntry.setText("results")
        ui.dbEntry.setText("mainDB_seqs.txt")   # typed: a bare name is in kmerDB/; it must exist (#151)
        ui.minimumReadsEntry.setText("12")
        ui.minShareEntry.setText("0.05")
        ui.numThreadsEntry.setText("3")   # #149: it reaches jellyfish and bowtie2 (it did nothing before)
        self.press_genotype()

        self.assertEqual(len(self.calls), 1)
        pairs, settings = self.calls[0]
        self.assertEqual(pairs, [("/r/b_1.fastq", "/r/b_2.fastq"), ("/r/a_1.fastq", "/r/a_2.fastq")])
        # The scratch folder is the batch's own (#152); ItsOwnScratchFolder covers it.
        self.assertEqual(dataclasses.replace(settings, scratch_dir="-"), window.genotypingpipeline.RunSettings(
            batch_dir="results", db_file=REPO + "/src/scripts/genotyping/kmerDB/mainDB_seqs.txt", min_reads=12,
            min_share=0.05, threads=3, installation_directory=REPO + "/", scratch_dir="-"))

    def test_no_threads_shows_its_dialog_and_runs_nothing(self):
        # #149: a whole number, but not one jellyfish and bowtie2 can run with.
        self.select("a")
        self.ui.outputFolderEntry.setText("results")
        self.ui.numThreadsEntry.setText("0")
        self.press_genotype()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.dialogs, [(window.QMessageBox.Warning, "Warning", "The number of threads should be at least 1.",
                                         "Number of threads is 0. Nothing was run.")])

    def test_a_bad_number_shows_its_dialog_and_runs_nothing(self):
        for entry, value, text in (
                ("numThreadsEntry", "eight", "Number of threads must be a whole number"),
                ("minimumReadsEntry", "1.5", "Minimum number of reads must be a whole number"),
                ("minShareEntry", "2%", "Minimum genotype share must be a number")):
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

    def test_the_minimum_share_is_labelled_and_filled_in(self):   # #292: it was "frequency", 0.02
        self.assertEqual(self.ui.label_4.text(), "Minimum genotype share")
        self.assertEqual(self.ui.minShareEntry.text(), "0.01")

    def test_a_minimum_share_outside_0_to_1_shows_its_dialog_and_runs_nothing(self):
        self.select("a")
        self.ui.outputFolderEntry.setText("results")
        self.ui.minShareEntry.setText("2")
        self.press_genotype()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.dialogs, [(window.QMessageBox.Warning, "Warning",
                                         "Minimum genotype share must be between 0 and 1 (0.01 is 1%)",
                                         "Minimum genotype share is 2.0. Nothing was run.")])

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

    def test_a_sample_with_warnings_makes_it_a_warning(self):
        # #237: a likely mixed infection is genotyping's first warning; the dialog's icon follows
        # batch.all_clean, as the other modules' do (#123).
        warned = batch.SampleResult("a", ok=True, warnings=["likely mixed infection: 2 genes with 2+ genotypes (…)"],
                                    log="/o/a_1_logFile.txt")
        self.assertEqual(self.finished([warned]), window.QMessageBox.Warning)

    def test_a_bad_input_starts_no_batch(self):
        self.press_genotype()
        self.assertIsNone(self.ui.batch)
        self.assertEqual(self.inputs(), dict.fromkeys(INPUTS, True))


class TheWindowStaysResponsive(WindowTestCase):
    """#139: the batch runs off the GUI thread, so the window repaints and answers while it runs."""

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
        self.patch(window.genotypingpipeline, "genotype_batch", slow)
        self.select("a")
        self.ui.outputFolderEntry.setText("results")
        self.press_genotype()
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
        self.patch(window.genotypingpipeline, "genotype_batch", chatty)
        self.select("b", "a")
        self.ui.outputFolderEntry.setText("results")
        seen.clear()
        self.press_genotype()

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
    """#139: a batch that waits, on its own thread, until the test lets it finish."""

    def setUp(self):
        super().setUp()
        self.started, self.release = threading.Event(), threading.Event()
        self.addCleanup(heldbatch.release_and_wait, self)   # #207: the batch ends while the window exists

        def held(pairs, settings, log=print, on_sample=None):
            self.started.set()
            self.release.wait(10)
            return [batch.SampleResult("a", ok=True)]
        self.patch(window.genotypingpipeline, "genotype_batch", held)
        self.select("a")
        self.ui.outputFolderEntry.setText("results")
        self.ui.runGenotyping()
        self.wait_until(self.started.is_set)

    def finish(self):
        self.release.set()
        self.wait_until(lambda: self.dialogs)

    def test_every_input_and_plot_are_disabled_and_the_button_says_running(self):
        self.assertEqual(self.inputs(), dict.fromkeys(INPUTS, False))
        self.assertEqual(self.ui.genotypeButton.text(), "Running\u2026")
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
        self.assertEqual(self.ui.genotypeButton.text(), "Genotype!")
        self.assertEqual(self.dialogs[0][:2], (window.QMessageBox.Information, "Genotyping finished"))


class APipelineCrash(WindowTestCase):
    """#139: an exception escaping the pipeline is a bug; the window says so instead of hanging."""

    def test_it_is_reported_and_the_window_can_be_used_again(self):
        def broken(pairs, settings, log=print, on_sample=None):
            log("first sample done")
            raise RuntimeError("boom")
        self.patch(window.genotypingpipeline, "genotype_batch", broken)
        self.select("a")
        self.ui.outputFolderEntry.setText("results")
        self.press_genotype()

        self.assertEqual([d[:3] for d in self.dialogs], [(
            window.QMessageBox.Critical, "Genotyping stopped",
            "Genotyping stopped unexpectedly. Samples that had finished keep their results; see the log "
            "for details.")])
        log = self.ui.logArea.toPlainText()
        self.assertIn("first sample done", log)
        self.assertIn("Genotyping stopped: RuntimeError: boom", log)
        self.assertIn("Traceback (most recent call last)", log)
        self.assertEqual(self.inputs(), dict.fromkeys(INPUTS, True))
        self.assertEqual(self.ui.genotypeButton.text(), "Genotype!")


@unittest.skipUnless(window is not None, "genotypingQt not importable: %s" % _IMPORT_ERR)
class CtrlCInTheTerminal(unittest.TestCase):
    """#139: the window can't be closed mid-batch, so Ctrl-C in the terminal must still end GRACy."""

    def test_it_ends_the_module(self):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from test_module_scaling import open_window
        self.assertTrue(open_window("genotyping/genotypingQt.py")["ctrl_c_ends_it"])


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

    def choose(self, cards, name=("rings", True)):
        self.ui.outputFolderEntry.setText(os.path.join(self.dir, "out"))
        self.patch(window.QFileDialog, "getOpenFileNames", staticmethod(lambda *a, **k: (cards, "")))
        asked = []
        self.patch(window.QInputDialog, "getText", staticmethod(lambda *a, **k: asked.append(1) or name))
        return asked

    def test_a_cancelled_file_dialog_draws_nothing_and_asks_no_name(self):
        # #168: it drew an empty plot and still asked for a name.
        asked = self.choose([])
        self.ui.plotGenotypes()
        self.assertEqual((self.plots, asked, self.dialogs), ([], [], []))
        self.assertEqual(self.ui.logArea.toPlainText(), "")

    def test_a_cancelled_or_blank_name_draws_nothing(self):
        # #168: it saved <folder>/.png.
        for name in (("rings", False), ("", True), ("   ", True)):
            with self.subTest(name=name):
                self.plots.clear()
                self.choose(["/o/a_1_IDCard.txt"], name)
                self.ui.plotGenotypes()
                self.assertEqual((self.plots, self.dialogs), ([], []))
                self.assertEqual(self.ui.logArea.toPlainText(), "")

    def test_a_drawing_error_is_a_warning_not_an_abort(self):
        # #168: a slot that raises aborts the window under PyQt 5.9 (15+ cards, a file that isn't a card).
        def broken(cards, path):
            raise KeyError("ul139")
        self.patch(window.genotypeplot, "plot_genotypes", broken)
        self.choose(["/o/notacard.txt"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.ui.plotGenotypes()
        self.assertEqual(self.dialogs, [(window.QMessageBox.Warning, "Plot", "The plot could not be drawn.",
                                         "KeyError: 'ul139'")])
        log = self.ui.logArea.toPlainText()
        self.assertTrue(log.startswith("Preparing plot....\nTraceback (most recent call last):"), log)
        self.assertTrue(log.endswith("KeyError: 'ul139'\n\nPlot failed\n"), log)
        self.assertNotIn("Plot ready!", log)
        self.assertIn("Traceback (most recent call last):", out.getvalue())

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
                       "matplotlib", "def getPrefix", "def collectKmers", "orderedHyperLoci", "repaint()"):
            self.assertNotIn(needle, src)


if __name__ == "__main__":
    unittest.main()
