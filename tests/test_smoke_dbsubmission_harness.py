"""Fast tests for the ENA-submission smoke harness's pure parts (tests/harness/smoke_dbsubmission.py), #70.

The real run (bash tests/harness/smoke_dbsubmission.sh) is manual. It must never contact ENA: curl and
webin-cli (java) are recording stubs, the password is a sentinel that must reach no file, and the run
happens with no network (unshare -rn), refusing to start if the network is reachable. These check the
stubs' canned replies parse as the module parses them, the password masking, the network refusal and
the sanity checks. Checks were fixed before the first real run.
"""

import shutil
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HARNESS = REPO / "tests" / "harness" / "smoke_dbsubmission.py"
WRAPPER = REPO / "tests" / "harness" / "smoke_dbsubmission.sh"
FIXTURES = REPO / "tests" / "fixtures" / "dbsubmission"


def load():
    import importlib.util
    spec = importlib.util.spec_from_file_location("smoke_dbsubmission", str(HARNESS))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# The module's own receipt parsing (dbsubmissionQt.py createNewProject / createNewSample /
# submitSamples), copied so the stubs' replies are checked against what the module will do with them.
def module_first_quoted(text, needles):
    for line in text.split("\n"):
        line = line.rstrip()
        if not line:
            return None
        for item in line.split("\""):
            if any(n in item for n in needles):
                return item
    return None


def module_webin_accessions(text):
    """After the module's `sed -i '/Processed/d'` and `sed -i '/^$/d'`."""
    lines = [l for l in text.split("\n") if "Processed" not in l and l != ""]
    run = experiment = ""
    for line in lines:
        for item in line.rstrip().split(" "):
            if ("ERR" in item or "SRR" in item or "DRR" in item) and "ERROR" not in item:
                run = item
            if "ERX" in item or "SRX" in item or "DRX" in item:
                experiment = item
    return run, experiment


class StubReplies(unittest.TestCase):

    def test_project_receipt_gives_the_fake_project_accession(self):
        h = load()
        for test in (True, False):
            text = h.curl_receipt("PROJECT", "GRACY_SMOKE_PROJECT", h.FAKE_PROJECT, test)
            self.assertEqual(module_first_quoted(text, ["PRJE"]), "PRJEB99001")

    def test_sample_receipt_gives_the_fake_sample_accession(self):
        h = load()
        for n in (1, 2):
            text = h.curl_receipt("SAMPLE", "sampleA", h.fake_accession("ERS", n), True)
            self.assertEqual(module_first_quoted(text, ["ERS", "SRS", "DRS"]), "ERS%07d" % (9000000 + n))

    def test_webin_output_gives_run_and_experiment_after_the_modules_sed(self):
        h = load()
        for test in (True, False):
            text = h.webin_output(["sampleA_1.fastq.gz", "sampleA_2.fastq.gz"], [250, 250], 2, test)
            self.assertIn("Processed", text)        # the lines the module deletes are there ...
            self.assertIn("\n\n", text)            # ... and so is the blank line its loop would stop at
            self.assertEqual(module_webin_accessions(text), ("ERR9000002", "ERX9000002"))

    def test_webin_error_output_gives_no_accessions(self):
        h = load()
        text = h.webin_error("FASTQ file not found: sampleA_1.fastq.gz")
        self.assertEqual(module_webin_accessions(text), ("", ""))


class Masking(unittest.TestCase):

    def test_password_is_masked_in_the_record(self):
        h = load()
        line = h.record_line("curl", ["-u", "%s:%s" % (h.USERNAME, h.SENTINEL), "-F", "x"])
        self.assertNotIn(h.SENTINEL, line)
        self.assertEqual(h.parse_record(line), ["curl", "-u", h.USERNAME + ":<PASSWORD>", "-F", "x"])

    def test_finds_files_holding_the_sentinel(self):
        h = load()
        d = Path(tempfile.mkdtemp(prefix="dbsub_sentinel_"))
        self.addCleanup(shutil.rmtree, str(d))
        (d / "a").mkdir()
        (d / "a" / "clean.txt").write_text("nothing here")
        (d / "a" / "leak.txt").write_text("pw=%s\n" % h.SENTINEL)
        self.assertEqual(h.files_containing(d, h.SENTINEL), ["a/leak.txt"])


class NetworkRefusal(unittest.TestCase):

    def test_no_network_is_ok(self):
        h = load()

        def fail(*a, **k):
            raise OSError("unreachable")
        self.assertEqual(h.network_reachable(resolve=fail, connect=fail), [])

    def test_resolving_or_connecting_is_reported(self):
        h = load()

        def fail(*a, **k):
            raise OSError("unreachable")

        class Conn:
            def close(self):
                pass
        self.assertEqual(len(h.network_reachable(resolve=lambda *a, **k: [("x",)], connect=fail)), 1)
        self.assertEqual(len(h.network_reachable(resolve=fail, connect=lambda *a, **k: Conn())), 1)

    def test_wrapper_runs_without_network_or_stdin(self):
        text = WRAPPER.read_text()
        self.assertRegex(text, r"exec unshare -rn timeout .*smoke_dbsubmission\.py\" \"\$@\" < /dev/null")


def calls_for(h, mode):
    """The calls a correct run of `mode` makes, as recorded (password masked, run folder as <RUN>)."""
    test = h.MODES[mode]["testSubmissionCombo"] == "Yes"
    url = h.TEST_URL if test else h.LIVE_URL
    user = h.USERNAME + ":<PASSWORD>"
    jar = "<RUN>/install/src/scripts/dbsubmission/utils/webin-cli-4.2.0.jar"
    calls = []
    if h.MODES[mode]["newProjectCombo"] == "Yes":
        calls.append(["curl", "-u", user, "-F", "SUBMISSION=@submission.xml", "-F", "PROJECT=@project.xml", url])
    for s in h.SAMPLES:
        if h.MODES[mode]["newSampleCombo"] == "Yes":
            calls.append(["curl", "-u", user, "-F", "SUBMISSION=@submission.xml", "-F", "SAMPLE=@%s_sample.xml" % s, url])
        calls.append(["java", "-Xmx2048m", "-jar", jar, "-context", "reads", "-userName", h.USERNAME,
                      "-password", "<PASSWORD>", "-manifest", s + "_manifestFile.txt", "-inputDir", "<RUN>/inputs"]
                     + (["-test"] if test else []) + ["-submit"])
    return calls


class TheWebinStub(unittest.TestCase):
    """#163: webin-cli reads the manifest's FASTQ names from -inputDir, as the real one does."""

    def setUp(self):
        import gzip, os
        self.d = Path(tempfile.mkdtemp(prefix="dbsub_stub_"))
        self.addCleanup(shutil.rmtree, str(self.d))
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        (self.d / "inputs").mkdir()
        (self.d / "work").mkdir()
        for mate in (1, 2):
            with gzip.open(str(self.d / "inputs" / ("sampleA_%d.fastq.gz" % mate)), "wt") as fh:
                fh.write("@r\nACGT\n+\nIIII\n")
        (self.d / "webin.jar").write_text("")
        (self.d / "work" / "m.txt").write_text("NAME\tsampleA\nFASTQ\tsampleA_1.fastq.gz\nFASTQ\tsampleA_2.fastq.gz\n")
        os.chdir(str(self.d / "work"))

    def call(self, *extra):
        import contextlib, io, os
        h = load()
        old = os.environ.get(h.CALLS_ENV)
        os.environ[h.CALLS_ENV] = str(self.d / "calls.log")
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                code = h.stub_main("java", ["-jar", str(self.d / "webin.jar"), "-manifest", "m.txt"] + list(extra) + ["-submit"])
        finally:
            if old is None:
                os.environ.pop(h.CALLS_ENV)
            else:
                os.environ[h.CALLS_ENV] = old
        return code, out.getvalue()

    def test_the_fastqs_are_found_in_the_input_folder(self):
        code, out = self.call("-inputDir", str(self.d / "inputs"))
        self.assertEqual(code, 0, out)

    def test_without_it_they_are_not_found(self):
        code, out = self.call()
        self.assertEqual(code, 3)
        self.assertIn("FASTQ file(s) not found", out)

    def test_an_empty_fastq_is_rejected_as_the_real_one_does(self):
        # #351: the failing sample's FASTQs exist but are empty, so the tables check passes it and webin-cli
        # rejects it.
        (self.d / "inputs" / "sampleA_2.fastq.gz").write_bytes(b"")
        code, out = self.call("-inputDir", str(self.d / "inputs"))
        self.assertEqual(code, 3)
        self.assertIn("ERROR : ", out)
        self.assertIn("sampleA_2.fastq.gz", out)


class CallChecks(unittest.TestCase):

    def test_correct_calls_pass(self):
        h = load()
        for mode in h.MODES:
            with self.subTest(mode=mode):
                self.assertEqual(h.check_calls(calls_for(h, mode), mode), [])

    def test_wrong_url_missing_test_flag_and_extra_calls_fail(self):
        h = load()
        calls = calls_for(h, "test")
        calls[0][-1] = h.LIVE_URL
        self.assertTrue(h.check_calls(calls, "test"))
        calls = calls_for(h, "test")
        calls[2].remove("-test")
        self.assertTrue(h.check_calls(calls, "test"))
        self.assertTrue(h.check_calls(calls_for(h, "live") + [calls_for(h, "live")[-1]], "live"))
        live = calls_for(h, "live")
        live[2].insert(-1, "-test")
        self.assertTrue(h.check_calls(live, "live"))

    def test_modes(self):
        h = load()
        self.assertEqual(h.MODES["test"]["testSubmissionCombo"], "Yes")
        self.assertEqual(h.MODES["live"]["testSubmissionCombo"], "No")
        self.assertEqual(len(calls_for(h, "test")), 5)
        self.assertEqual(len(calls_for(h, "existing")), 2)


class AccessionChecks(unittest.TestCase):

    def test_expected_accessions(self):
        h = load()
        self.assertEqual(h.expected_accessions("test")["sampleB"],
                         ("PRJEB99001", "ERS9000002", "ERR9000002", "ERX9000002"))
        # existing project and samples: the accessions come from the reads table
        self.assertEqual(h.expected_accessions("existing")["sampleA"],
                         ("PRJEB00000", "ERS0000001", "ERR9000001", "ERX9000001"))

    def test_accession_table(self):
        h = load()
        want = h.expected_accessions("test")
        good = "SampleAlias\tSampleAccession\tRunAccession\tExperimentAccession\n" + "".join(
            "%s\t%s\t%s\t%s\n" % (s, want[s][1], want[s][2], want[s][3]) for s in h.SAMPLES)
        self.assertEqual(h.check_accession_table(good, want), [])
        self.assertTrue(h.check_accession_table(good.replace("ERR9000002", ""), want))
        self.assertTrue(h.check_accession_table(good.replace("ERS9000001", "ERS9000002"), want))

    def test_existing_samples_keep_their_own_accessions_91(self):
        # #91: with existing samples every sample got the reads table's last row's accession. Fixed: a
        # failure now (it was noted as a known bug until the fix).
        h = load()
        want = h.expected_accessions("existing")

        def table(sample_accessions):
            return "SampleAlias\tSampleAccession\tRunAccession\tExperimentAccession\n" + "".join(
                "%s\t%s\t%s\t%s\n" % (s, a, want[s][2], want[s][3]) for s, a in zip(h.SAMPLES, sample_accessions))
        self.assertEqual(h.check_accession_table(table(["ERS0000001", "ERS0000002"]), want), [])
        self.assertTrue(h.check_accession_table(table(["ERS0000002", "ERS0000002"]), want))
        self.assertFalse(hasattr(h, "accession_table_status"))   # no known-bug allowance left

    def test_manifest(self):
        h = load()
        want = h.expected_accessions("test")["sampleA"]
        text = ("INSTRUMENT\tIllumina MiSeq\nINSERT_SIZE\t300\nLIBRARY_SOURCE\tGENOMIC\nLIBRARY_SELECTION\tRANDOM\n"
                "STUDY\tPRJEB99001\nSAMPLE\tERS9000001\nNAME\tsampleA\n"
                "LIBRARY_STRATEGY\tWGS\nFASTQ\tsampleA_1.fastq.gz\nFASTQ\tsampleA_2.fastq.gz\n")
        self.assertEqual(h.check_manifest(text, "sampleA", want), [])
        self.assertTrue(h.check_manifest(text.replace("PRJEB99001", "PRJEB00000"), "sampleA", want))
        self.assertTrue(h.check_manifest(text.replace("FASTQ\tsampleA_2.fastq.gz\n", ""), "sampleA", want))


class BatchChecks(unittest.TestCase):
    """Since the command-runner migration (#50): per-sample logs, FAILED markers and batch_summary.txt
    in the working folder; --with-failing-sample puts `broken` (FASTQs that don't exist) first."""

    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="dbsub_batch_"))
        self.addCleanup(shutil.rmtree, str(self.d))

    def test_summary_and_markers(self):
        h = load()
        (self.d / "batch_summary.txt").write_text("2 of 3 samples completed.\nFailed:\n  broken: ...\n")
        (self.d / "broken_FAILED").write_text("GRACy: this sample FAILED\nstage: reads submission\ntool: java\n")
        self.assertTrue(h.check_batch(self.d, list(h.SAMPLES), [h.BROKEN]))       # webin's own error missing
        (self.d / "broken_FAILED").write_text("stage: reads submission\ntool: java\nERROR : FASTQ file(s) not found\n")
        self.assertEqual(h.check_batch(self.d, list(h.SAMPLES), [h.BROKEN]), [])
        (self.d / "sampleA_FAILED").write_text("x")
        self.assertTrue(h.check_batch(self.d, list(h.SAMPLES), [h.BROKEN]))

    def test_wrong_count_or_stage_fails(self):
        h = load()
        (self.d / "batch_summary.txt").write_text("3 of 3 samples completed.\n")
        self.assertTrue(h.check_batch(self.d, list(h.SAMPLES), [h.BROKEN]))
        (self.d / "batch_summary.txt").write_text("2 of 3 samples completed.\n")
        (self.d / "broken_FAILED").write_text("stage: sample registration\ntool: curl\n")
        self.assertTrue(h.check_batch(self.d, list(h.SAMPLES), [h.BROKEN]))

    def test_runner_files_are_listed_but_not_fingerprinted(self):
        h = load()
        files = h.expected_files("test", failing=True)
        for name in ("sampleA_logFile.txt", "sampleA_tools.log", "batch_summary.txt", "project_logFile.txt",
                     "project_tools.log", "broken_FAILED", "broken_manifestFile.txt", "broken_sample.xml"):
            self.assertIn(name, files)
        self.assertNotIn("project_logFile.txt", h.expected_files("existing"))
        self.assertNotIn("broken_sample.xml", h.expected_files("existing", failing=True))
        for name in ("sampleA_logFile.txt", "project_tools.log", "batch_summary.txt", "broken_FAILED",
                     "broken_manifestFile.txt"):
            self.assertFalse(h.fingerprinted(name, failing=True), name)
        self.assertTrue(h.fingerprinted("sampleA_manifestFile.txt", failing=True))

    def test_each_sample_has_its_own_receipts_and_no_fastq_links_163(self):
        h = load()
        files = h.expected_files("test")
        for s in h.SAMPLES:
            self.assertIn(s + "_fastqReceipt.txt", files)
            self.assertIn(s + "_sampleReceipt.txt", files)
            self.assertNotIn(s + "_1.fastq.gz", files)
        self.assertNotIn("fastqReceipt", files)
        self.assertNotIn("sampleReceipt.txt", files)
        self.assertNotIn("sampleA_sampleReceipt.txt", h.expected_files("existing"))
        self.assertIn("broken_fastqReceipt.txt", h.expected_files("existing", failing=True))

    def test_the_start_folder_must_stay_empty_163(self):
        h = load()
        self.assertEqual(h.check_start_folder(self.d), [])
        (self.d / "sampleReceipt.txt").write_text("x")
        problems = h.check_start_folder(self.d)
        self.assertEqual(len(problems), 1)
        self.assertIn("sampleReceipt.txt", problems[0])

    def test_failing_tables_put_broken_first(self):
        h = load()
        samples, reads = h.write_failing_tables(self.d)
        rows = [l.split("\t") for l in Path(reads).read_text().splitlines()]
        self.assertEqual([r[2] for r in rows[1:]], [h.BROKEN] + list(h.SAMPLES))   # sampleB stays last (#91)
        self.assertEqual(rows[1][8:], ["broken_1.fastq.gz", "broken_2.fastq.gz"])
        self.assertEqual({len(r) for r in rows}, {10})
        srows = [l.split("\t") for l in Path(samples).read_text().splitlines()]
        self.assertEqual([r[0] for r in srows[1:]], [h.BROKEN] + list(h.SAMPLES))
        self.assertEqual({len(r) for r in srows}, {15})   # with the collection date (#349)

    def test_the_broken_samples_fastqs_exist_but_are_empty(self):
        # #351: the tables check refuses a reads-table row whose FASTQs aren't there, before anything is sent.
        h = load()
        h.write_failing_fastqs(self.d)
        self.assertEqual(sorted(p.name for p in self.d.iterdir()), ["broken_1.fastq.gz", "broken_2.fastq.gz"])
        self.assertEqual({p.stat().st_size for p in self.d.iterdir()}, {0})

    def test_broken_calls_are_split_off(self):
        h = load()
        calls = calls_for(h, "test")
        broken = [["curl", "-F", "SAMPLE=@broken_sample.xml"], ["java", "-manifest", "broken_manifestFile.txt"]]
        others, mine = h.split_calls(broken[:1] + calls[:1] + broken[1:] + calls[1:])
        self.assertEqual(others, calls)
        self.assertEqual(mine, broken)


class Fixtures(unittest.TestCase):

    def rows(self, name):
        return [l.split("\t") for l in (FIXTURES / name).read_text().splitlines()]

    def test_table_shapes(self):
        # project: alias, name, title, description; samples: 15 columns (the date since #349); reads: 10 columns
        for name, width in (("project.tsv", 4), ("samples.tsv", 15), ("reads.tsv", 10)):
            with self.subTest(table=name):
                rows = self.rows(name)
                self.assertGreater(len(rows), 1)
                self.assertEqual({len(r) for r in rows}, {width})

    def test_reads_table_names_the_samples_and_their_files(self):
        h = load()
        rows = self.rows("reads.tsv")[1:]
        self.assertEqual([r[2] for r in rows], list(h.SAMPLES))
        for r in rows:
            self.assertEqual(r[8:], [r[2] + "_1.fastq.gz", r[2] + "_2.fastq.gz"])
        self.assertEqual([r[0] for r in self.rows("samples.tsv")[1:]], list(h.SAMPLES))


DRIVE_HEADLESS = r"""
import json, sys
sys.path.insert(0, %(utils)r)
import importlib.util
from pathlib import Path
spec = importlib.util.spec_from_file_location("smoke_dbsubmission", %(harness)r)
h = importlib.util.module_from_spec(spec); spec.loader.exec_module(h)
import dbsubmissionpipeline
seen = {}
def fake(pairs, settings, log=print, on_sample=None):
    seen["pairs"] = [[Path(a).name, Path(b).name] for a, b in pairs]
    seen["settings"] = {k: getattr(settings, k) for k in settings.__dataclass_fields__}
    seen["cwd"] = str(Path.cwd())
    return []
dbsubmissionpipeline.submit_batch = fake
h.run_mode(Path(%(run_dir)r), %(mode)r, failing=%(failing)r)
seen["qt"] = sorted(m for m in sys.modules if m.startswith("PyQt"))
print(json.dumps(seen))
"""


class DrivesThePipelineHeadless(unittest.TestCase):
    """#137: the harness calls submit_batch itself, with no window and no Qt."""

    def drive(self, mode, failing=False):
        import json, subprocess, sys
        run_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, run_dir)
        code = DRIVE_HEADLESS % {"utils": str(REPO / "src" / "scripts" / "utils"), "harness": str(HARNESS),
                                 "run_dir": run_dir, "mode": mode, "failing": failing}
        out = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return run_dir, json.loads(out.stdout.strip().splitlines()[-1])

    def test_the_settings_each_mode_builds(self):
        import os
        h = load()
        for mode, (test, project, samples) in (("test", (True, True, True)), ("live", (False, True, True)),
                                               ("existing", (True, False, False))):
            with self.subTest(mode=mode):
                run_dir, seen = self.drive(mode)
                fixtures = str(REPO / "tests" / "fixtures" / "dbsubmission")
                self.assertEqual(seen["pairs"], [["sampleA_1.fastq.gz", "sampleA_2.fastq.gz"],
                                                 ["sampleB_1.fastq.gz", "sampleB_2.fastq.gz"]])
                self.assertEqual(seen["settings"], {
                    "test_submission": test, "new_project": project, "new_samples": samples,
                    "project_table": fixtures + "/project.tsv", "sample_table": fixtures + "/samples.tsv",
                    "reads_table": fixtures + "/reads.tsv", "username": h.USERNAME, "password": h.SENTINEL,
                    "batch_dir": run_dir + "/work", "input_dir": run_dir + "/inputs",
                    "installation_directory": run_dir + "/install/"})
                self.assertEqual(seen["cwd"], run_dir + "/start")   # the pipeline makes the batch folder (#163)
                self.assertFalse(os.path.exists(run_dir + "/work"))
                self.assertEqual(seen["qt"], [])

    def test_the_broken_sample_runs_first(self):
        _, seen = self.drive("test", failing=True)
        self.assertEqual(seen["pairs"][0], ["broken_1.fastq.gz", "broken_2.fastq.gz"])
        self.assertEqual(len(seen["pairs"]), 3)


class ThroughTheWindow(unittest.TestCase):
    """#142 --via-window: each mode's batch runs through the real window, offscreen, on its worker thread."""

    def setUp(self):
        self.h = load()

    def window(self, **over):
        seen = {"dialog": ["Warning", "ENA submission finished", "2 of 3 samples completed.\n..."],
                "ticks": 900, "max_gap": 0.2, "shown": "Submitting reads for sample sampleA....\n"}
        seen.update(over)
        return seen

    def test_a_good_run_passes(self):
        self.assertEqual(self.h.check_window(self.window()), [])

    def test_no_dialog(self):
        self.assertIn("no end-of-batch dialog", self.h.check_window(self.window(dialog=None))[0])

    def test_the_wrong_dialog(self):
        for dialog in (["Information", "ENA submission finished", "2 of 3 samples completed."],
                       ["Critical", "ENA submission stopped", "ENA submission stopped unexpectedly."],
                       ["Warning", "ENA submission stopped", "The project could not be created"],
                       ["Warning", "ENA submission finished", "1 of 3 samples completed."]):
            with self.subTest(dialog=dialog):
                self.assertTrue(self.h.check_window(self.window(dialog=dialog)))

    def test_a_frozen_window(self):
        problems = self.h.check_window(self.window(max_gap=7.5))
        self.assertEqual(len(problems), 1)
        self.assertIn("7.5 s", problems[0])

    def test_the_password_shown_anywhere_fails(self):
        problems = self.h.check_window(self.window(shown="curl -u Webin-00000:%s\n" % self.h.SENTINEL))
        self.assertEqual(len(problems), 1)
        self.assertIn("password", problems[0])
        self.assertNotIn(self.h.SENTINEL, problems[0])

    def test_it_needs_the_failing_sample(self):
        import contextlib, io
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit):
            self.h.main(["--via-window"])
        self.assertIn("--via-window checks the --with-failing-sample batch", err.getvalue())

    def test_each_mode_sets_the_windows_dropdowns_and_fields(self):
        import importlib.util, json, os, subprocess, sys
        if not importlib.util.find_spec("PyQt5"):
            self.skipTest("needs PyQt5 (the app env, src/condaApp)")
        h = self.h
        for mode, (test, project, samples) in (("test", (True, True, True)), ("live", (False, True, True)),
                                               ("existing", (True, False, False))):
            with self.subTest(mode=mode):
                run_dir = tempfile.mkdtemp()
                self.addCleanup(shutil.rmtree, run_dir)
                code = (DRIVE_HEADLESS
                        .replace("import json, sys", "import json, os, sys\nhere = os.getcwd()")
                        .replace("seen = {}", "seen = {}; window = {}")
                        .replace("failing=%(failing)r)", "failing=%(failing)r, window=window)")
                        .replace("print(json.dumps(seen))",
                                 "seen['window'] = window; seen['cwd_kept'] = os.getcwd() == here; "
                                 "print(json.dumps(seen))"))
                code = code % {"utils": str(REPO / "src" / "scripts" / "utils"), "harness": str(HARNESS),
                               "run_dir": run_dir, "mode": mode, "failing": True}
                out = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     universal_newlines=True, env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
                self.assertEqual(out.returncode, 0, out.stderr)
                seen = json.loads(out.stdout.strip().splitlines()[-1])
                tables = run_dir + "/tables/"
                self.assertEqual(seen["settings"], {
                    "test_submission": test, "new_project": project, "new_samples": samples,
                    "project_table": str(REPO / "tests" / "fixtures" / "dbsubmission") + "/project.tsv",
                    "sample_table": tables + "samples.tsv", "reads_table": tables + "reads.tsv",
                    "username": h.USERNAME, "password": h.SENTINEL,
                    "batch_dir": run_dir + "/work", "input_dir": run_dir + "/inputs",
                    "installation_directory": run_dir + "/install/"})
                # Submit pressed from the folder GRACy was started from; the batch folder chosen (#163)
                self.assertEqual(seen["cwd"], run_dir + "/start")
                self.assertEqual(seen["window"]["output_folder"], run_dir + "/work")
                self.assertEqual(seen["pairs"][0], ["broken_1.fastq.gz", "broken_2.fastq.gz"])
                self.assertEqual(seen["window"]["dialog"][:2], ["Information", "ENA submission finished"])
                # A batch shorter than a tick (as `existing` is) still has a measured gap: from Submit
                # to the dialog, not "no gap at all".
                self.assertLess(seen["window"]["max_gap"], self.h.MAX_FROZEN_S)
                self.assertIn("PyQt5", " ".join(seen["qt"]))
                self.assertTrue(seen["cwd_kept"])


class BadTables(unittest.TestCase):
    """--bad-tables (#351): tables the pipeline must refuse through the window before anything is sent."""

    def setUp(self):
        self.h = load()

    def test_the_pipeline_refuses_them_with_the_expected_lines(self):
        import os
        import dbsubmissionpipeline as dp
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(folder))
        inputs = folder / "inputs"
        inputs.mkdir()
        for s in self.h.SAMPLES:
            for m in (1, 2):
                (inputs / ("%s_%d.fastq.gz" % (s, m))).write_bytes(b"x")
        samples, reads = self.h.write_bad_tables(folder / "tables")
        pairs = [(str(inputs / (s + "_1.fastq.gz")), str(inputs / (s + "_2.fastq.gz"))) for s in self.h.SAMPLES]
        for mode, m in self.h.MODES.items():
            with self.subTest(mode=mode):
                settings = dp.RunSettings(
                    test_submission=True, new_project=m["newProjectCombo"] == "Yes",
                    new_samples=m["newSampleCombo"] == "Yes", project_table=str(FIXTURES / "project.tsv"),
                    sample_table=str(samples), reads_table=str(reads), username="u", password="p",
                    batch_dir=str(folder / "work"), input_dir=str(inputs), installation_directory="/x/")
                problems = dp.check_inputs(pairs, settings)
                self.assertEqual([(p.text, p.detail.splitlines()) for p in problems],
                                 [(dp.TABLES_REFUSED, self.h.BAD_TABLE_LINES[mode])])
                self.assertGreaterEqual(len(problems[0].detail.splitlines()), 2)

    def window(self, **over):
        seen = {"dialog": ["Warning", "Warning", "The tables need fixing: nothing was sent."],
                "detail": "\n".join(self.h.BAD_TABLE_LINES["test"]), "ticks": 2, "max_gap": 0.1, "shown": ""}
        seen.update(over)
        return seen

    def test_a_refusal_passes(self):
        self.assertEqual(self.h.check_refusal(self.window(), "test", calls="", work_made=False), [])

    def test_anything_sent_or_made_or_a_wrong_dialog_fails(self):
        for kw in (dict(calls='["curl"]\n'), dict(work_made=True)):
            with self.subTest(**kw):
                args = dict(calls="", work_made=False)
                args.update(kw)
                self.assertTrue(self.h.check_refusal(self.window(), "test", **args))
        for over in (dict(dialog=None), dict(detail="Reads table: no row for sample sampleB."),
                     dict(dialog=["Warning", "ENA submission finished", "2 of 2 samples completed."]),
                     dict(shown=self.h.SENTINEL)):
            with self.subTest(over=over):
                self.assertTrue(self.h.check_refusal(self.window(**over), "test", calls="", work_made=False))

    def test_not_with_the_golden_or_the_failing_sample(self):
        import contextlib, io
        for extra in (["--golden", "x"], ["--record", "x"], ["--with-failing-sample"], ["--awkward-tables"],
                      ["--outputs", "x"]):
            with self.subTest(extra=extra):
                err = io.StringIO()
                with contextlib.redirect_stderr(err), self.assertRaises(SystemExit):
                    self.h.main(["--bad-tables"] + extra)


class AwkwardTables(unittest.TestCase):
    """--awkward-tables (#348): the tables it writes read back, through the pipeline's own reader, as
    the values the harness then checks the XMLs and manifests against."""

    def test_they_read_back_as_typed(self):
        h = load()
        import dbsubmissionpipeline as dp
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(folder))
        paths = h.write_awkward_tables(folder)
        for name, path in paths.items():
            self.assertEqual(dp._read_table(str(path)), h.TYPED[name], name)
        for name in ("project.tsv", "samples.tsv"):   # their accents are Windows-1252, as Excel saves them
            self.assertRaises(UnicodeDecodeError, paths[name].read_bytes().decode, "utf-8")
        self.assertIn("Hôpital Necker", h.TYPED["samples.tsv"][0])
        self.assertTrue(any('"' in v for v in h.TYPED["samples.tsv"][1]))


if __name__ == "__main__":
    unittest.main()
