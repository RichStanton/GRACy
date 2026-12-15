"""The headless ENA submission pipeline (src/scripts/utils/dbsubmissionpipeline.py), #137 / ADR-0007.

No Qt and no network, so these run in CI: a fake installation holds the submission template and stub
`curl` and `java` scripts (the runner calls them by path) that answer as ENA's drop box and webin-cli
do, or fail, as the environment variables STUB_CURL and STUB_JAVA say.
"""

import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UTILS = os.path.join(REPO, "src", "scripts", "utils")
sys.path.insert(0, UTILS)
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "dbsubmission", "utils"))

import batch  # noqa: E402
import dbsubmissionpipeline as dp  # noqa: E402
import toolrunner  # noqa: E402

PASSWORD = "S3NT1NEL-pw"

CURL = r"""#!/bin/sh
case "$STUB_CURL" in
  error) echo '<RECEIPT success="false"><MESSAGES><ERROR>Login failed</ERROR></MESSAGES></RECEIPT>'; exit 0 ;;
esac
for a in "$@"; do
  case "$a" in
    PROJECT=*) echo '<PROJECT accession="PRJEB0001" alias="proj" status="PRIVATE"/>'; exit 0 ;;
    SAMPLE=*) echo '<SAMPLE accession="ERS0001" alias="s" status="PRIVATE"/>'; exit 0 ;;
  esac
done
exit 2
"""

JAVA = r"""#!/bin/sh
# Only the -inputDir value is written down (#163): every argument would put the password in a file.
prev=""
for a in "$@"; do
  if [ "$prev" = "-inputDir" ] && [ -n "$STUB_INPUTDIR" ]; then echo "$a" >> "$STUB_INPUTDIR"; fi
  prev="$a"
done
# What the batch folder's accession table holds while the upload runs (#173).
if [ -n "$STUB_TABLE" ]; then cat accessionNumbersTable.txt >> "$STUB_TABLE" 2>/dev/null || echo "(no table)" >> "$STUB_TABLE"; fi
case "$STUB_JAVA" in
  fail) echo "ERROR: Invalid submission"; exit 1 ;;
esac
echo "INFO : The submission has been completed successfully. The following experiment accession was assigned to the submission: ERX0001"
echo "INFO : The submission has been completed successfully. The following run accession was assigned to the submission: ERR0001"
"""

READS_HEADER = "project\tsample\talias\tinstrument\tinsert\tsource\tselection\tstrategy\tfq1\tfq2\n"
SAMPLES_HEADER = "alias\tcenter\ttitle\ttaxon\tname\tgeo\thost\thealth\tsource\tsex\thostname\tcollector\tinstitution\tisolate\tdate\n"


class Install(unittest.TestCase):
    """A fake installation, a batch folder, an inputs folder and a caller's folder."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.install = os.path.join(self.dir, "install") + "/"
        for name, text in (("curl", CURL), ("java", JAVA)):   # each where the runner runs it from
            bins = self.install + "src/" + toolrunner.TOOLS[name][0] + "/bin/"
            os.makedirs(bins, exist_ok=True)
            with open(bins + name, "w") as fh:
                fh.write(text)
            os.chmod(bins + name, os.stat(bins + name).st_mode | stat.S_IXUSR)
        template = self.install + "src/scripts/dbsubmission/utils/"
        os.makedirs(template)
        shutil.copyfile(os.path.join(REPO, "src", "scripts", "dbsubmission", "utils", "submission.xml"),
                        template + "submission.xml")
        self.inputs = os.path.join(self.dir, "inputs")
        self.batch_dir = os.path.join(self.dir, "batch")
        self.caller = os.path.join(self.dir, "caller")
        for d in (self.inputs, self.batch_dir, self.caller):
            os.mkdir(d)
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.caller)
        for var in ("PATH", "STUB_CURL", "STUB_JAVA", "STUB_INPUTDIR", "STUB_TABLE"):
            self.addCleanup(self.restore, var, os.environ.get(var))
        self.lines = []
        self.reads = self.table("reads.tsv", READS_HEADER)
        self.samples = self.table("samples.tsv", SAMPLES_HEADER)
        self.project = self.table("project.tsv", "alias\tname\ttitle\tdescription\nproj\tP\tT\tD\n")

    @staticmethod
    def restore(var, value):
        if value is None:
            os.environ.pop(var, None)
        else:
            os.environ[var] = value

    def table(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def pair(self, name):
        return (os.path.join(self.inputs, name + "_1.fastq.gz"), os.path.join(self.inputs, name + "_2.fastq.gz"))

    def reads_row(self, name):
        """The sample's reads-table row, and the two FASTQs it names in the input folder (#351 checks they
        are there)."""
        with open(self.reads, "a") as fh:
            fh.write("PRJEB9\tERS9\t%s\tIllumina\t300\tGENOMIC\tRANDOM\tWGS\t%s_1.fastq.gz\t%s_2.fastq.gz\n"
                     % (name, name, name))
        self.fastqs(name)

    def fastqs(self, name):
        for mate in (1, 2):
            with open(os.path.join(self.inputs, "%s_%d.fastq.gz" % (name, mate)), "w") as fh:
                fh.write("@r\nACGT\n+\nIIII\n")

    def settings(self, **overrides):
        values = dict(test_submission=True, new_project=False, new_samples=False, project_table=self.project,
                      sample_table=self.samples, reads_table=self.reads, username="user", password=PASSWORD,
                      batch_dir=self.batch_dir, input_dir=self.inputs, installation_directory=self.install)
        values.update(overrides)
        return dp.RunSettings(**values)

    def run_batch(self, pairs, on_sample=None, **overrides):
        return dp.submit_batch(list(pairs), self.settings(**overrides), log=self.lines.append, on_sample=on_sample)

    def out(self, name):
        return os.path.join(self.batch_dir, name)

    def read(self, name):
        with open(self.out(name)) as fh:
            return fh.read()

    def files_with(self, text):
        found = []
        for root, _, files in os.walk(self.dir):
            for f in files:
                path = os.path.join(root, f)
                if os.path.islink(path):
                    continue
                with open(path, errors="replace") as fh:
                    if text in fh.read() and not path.startswith(self.install):
                        found.append(path)
        return found


class NoWindowNeeded(unittest.TestCase):

    def test_importing_the_pipeline_loads_no_qt(self):
        code = ("import sys; sys.path.insert(0, %r); import dbsubmissionpipeline; "
                "print(sorted(m for m in sys.modules if m.split('.')[0] == 'PyQt5'))" % UTILS)
        out = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "[]")


class Credentials(Install):

    def test_the_settings_never_show_the_password(self):
        settings = self.settings()
        self.assertNotIn(PASSWORD, repr(settings))
        self.assertNotIn(PASSWORD, str(settings))
        self.assertEqual(settings.password, PASSWORD)

    def test_a_failed_project_creation_leaves_the_password_nowhere(self):
        self.reads_row("s1")
        os.environ["STUB_CURL"] = "error"
        with self.assertRaises(dp.SubmissionStopped):
            self.run_batch([self.pair("s1")], new_project=True)
        self.assertEqual(self.files_with(PASSWORD), [])
        self.assertFalse(any(PASSWORD in l for l in self.lines))
        self.assertIn("project_tools.log", os.listdir(self.batch_dir))


class Stops(Install):
    """The two stops before any sample (#137 decision 5): today's texts, no summary, no table."""

    def setUp(self):
        super().setUp()
        self.reads_row("s1")

    def assertNothingSummarised(self):
        self.assertNotIn(batch.SUMMARY_NAME, os.listdir(self.batch_dir))
        self.assertNotIn("accessionNumbersTable.txt", os.listdir(self.batch_dir))

    def test_a_missing_template(self):
        os.remove(self.install + "src/scripts/dbsubmission/utils/submission.xml")
        with self.assertRaises(dp.SubmissionStopped) as caught:
            self.run_batch([self.pair("s1")])
        self.assertEqual(caught.exception.text, "The submission template could not be copied: nothing was submitted.")
        self.assertIn("submission.xml", caught.exception.detail)
        self.assertNothingSummarised()

    def test_a_failed_project_creation(self):
        os.environ["STUB_CURL"] = "error"
        with self.assertRaises(dp.SubmissionStopped) as caught:
            self.run_batch([self.pair("s1")], new_project=True)
        self.assertTrue(caught.exception.text.startswith("The project could not be created: nothing was submitted.\n"))
        self.assertEqual(caught.exception.detail,
                         "See project_logFile.txt and project_tools.log in " + self.batch_dir)
        self.assertIn("ERROR creating the project", self.read("project_logFile.txt"))
        self.assertNothingSummarised()
        self.assertEqual(os.getcwd(), self.caller)


class ABatch(Install):

    def test_a_failed_sample_and_the_batch_carries_on(self):
        # Was a sample with no reads-table row, which #351 refuses before anything is sent; webin-cli
        # failing for one sample is the same path.
        self.reads_row("s1")
        self.reads_row("s2")

        class FailsS1(dp.ToolRunner):
            def run(self, *args, **kwargs):
                os.environ["STUB_JAVA"] = "fail" if "s1_manifestFile.txt" in args else ""
                return super().run(*args, **kwargs)
        old = dp.ToolRunner
        dp.ToolRunner = FailsS1
        self.addCleanup(setattr, dp, "ToolRunner", old)
        results = self.run_batch([self.pair("s1"), self.pair("s2")])
        self.assertEqual([(r.name, r.ok) for r in results], [("s1", False), ("s2", True)])
        self.assertEqual(results[0].stage, "reads submission")
        self.assertIn("s1_FAILED", os.listdir(self.batch_dir))
        self.assertIn("1 of 2 samples completed", self.read(batch.SUMMARY_NAME))
        self.assertEqual(self.read("accessionNumbersTable.txt"),
                         "SampleAlias\tSampleAccession\tRunAccession\tExperimentAccession\n"
                         "s1\tERS9\t\t\ns2\tERS9\tERR0001\tERX0001\n")
        self.assertTrue(any("Sample s1 FAILED in stage reads submission" in l for l in self.lines))

    def test_new_project_and_samples(self):
        self.reads_row("s1")
        with open(self.samples, "a") as fh:
            fh.write("s1\tC\tT\t10359\tHCMV\tUnited Kingdom\thuman\tsick\tblood\tF\tHomo sapiens\tme\tus\ti1\t2019-03-15\n")
        results = self.run_batch([self.pair("s1")], new_project=True, new_samples=True)
        self.assertEqual([r.ok for r in results], [True])
        self.assertIn("A project was created on ENA with the accession number: PRJEB0001\n\n", self.lines)
        self.assertIn("STUDY\tPRJEB0001\nSAMPLE\tERS0001\n", self.read("s1_manifestFile.txt"))

    def test_each_run_starts_with_no_accessions(self):
        # Today the accessions were class attributes of the window: a later run showed an earlier one's.
        # The second run goes to a folder of its own: one holding a submission is refused (#163).
        self.reads_row("s1")
        self.run_batch([self.pair("s1")])
        self.assertIn("s1\tERS9\tERR0001\tERX0001\n", self.read("accessionNumbersTable.txt"))
        os.environ["STUB_JAVA"] = "fail"
        again = os.path.join(self.dir, "again")
        results = self.run_batch([self.pair("s1")], batch_dir=again)
        self.assertFalse(results[0].ok)
        with open(os.path.join(again, "accessionNumbersTable.txt")) as fh:
            self.assertIn("s1\tERS9\t\t\n", fh.read())

    def test_samples_run_in_selection_order_each_announced_first(self):
        seen = []
        self.reads_row("zeta")
        self.reads_row("alpha")
        pairs = [self.pair("zeta"), self.pair("alpha")]
        results = self.run_batch(pairs, on_sample=lambda pair: seen.append(
            (pair, os.path.exists(self.out(dp.get_prefix(os.path.basename(pair[0]), gz=True) + "_logFile.txt")))))
        self.assertEqual([r.name for r in results], ["zeta", "alpha"])
        self.assertEqual(seen, [(pairs[0], False), (pairs[1], False)])

    def test_a_completed_sample_carries_its_log(self):
        # #165: it was SampleResult(ok=True), with no log path; batch.record_success, as the other pipelines.
        self.reads_row("s1")
        results = self.run_batch([self.pair("s1")])
        self.assertEqual(results[0].ok, True)
        self.assertEqual(results[0].log, self.out("s1_logFile.txt"))

    def test_only_the_summary_goes_to_the_terminal(self):
        # #165: the cleaned webin-cli receipt (already a file) and each sample's accessions were printed too.
        import contextlib, io
        self.reads_row("s1")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            results = self.run_batch([self.pair("s1")])
        self.assertEqual(out.getvalue(), batch.format_summary(results) + "\n")

    def test_it_works_in_the_batch_folder_and_gives_the_callers_folder_back(self):
        self.reads_row("s1")
        self.run_batch([self.pair("s1")])
        self.assertEqual(os.getcwd(), self.caller)
        self.assertEqual(os.listdir(self.caller), [])
        self.assertIn("submission.xml", os.listdir(self.batch_dir))

    def test_webin_cli_reads_the_fastqs_from_the_input_folder_with_no_links(self):
        # #163: the FASTQs were symlinked into the folder it worked in, as webin-cli read the manifest's
        # names from there; -inputDir names their folder instead.
        self.reads_row("s1")
        os.environ["STUB_INPUTDIR"] = os.path.join(self.dir, "inputdir.txt")
        self.run_batch([self.pair("s1")])
        with open(os.environ["STUB_INPUTDIR"]) as fh:
            self.assertEqual(fh.read(), self.inputs + "\n")
        self.assertIn("FASTQ\ts1_1.fastq.gz\nFASTQ\ts1_2.fastq.gz\n", self.read("s1_manifestFile.txt"))
        self.assertEqual([f for f in os.listdir(self.batch_dir) if os.path.islink(self.out(f))], [])

    def test_each_samples_receipts_are_its_own(self):
        # #163: sampleReceipt.txt and fastqReceipt had one name for every sample, so only the last
        # sample's were kept.
        with open(self.samples, "a") as fh:
            for name in ("s1", "s2"):
                self.reads_row(name)
                fh.write(name + "\tC\tT\t10359\tHCMV\tUnited Kingdom\thuman\tsick\tblood\tF\tHomo sapiens\tme\tus\ti1\t2019-03-15\n")
        self.run_batch([self.pair("s1"), self.pair("s2")], new_project=True, new_samples=True)
        receipts = sorted(f for f in os.listdir(self.batch_dir) if "Receipt" in f)
        self.assertEqual(receipts, ["projectReceipt", "s1_fastqReceipt.txt", "s1_sampleReceipt.txt",
                                    "s2_fastqReceipt.txt", "s2_sampleReceipt.txt"])
        self.assertIn("ERS0001", self.read("s2_sampleReceipt.txt"))
        self.assertIn("ERR0001", self.read("s2_fastqReceipt.txt"))


class TheAccessionTableAsTheBatchRuns(Install):
    """#173: the table was written only after the last sample, so a stopped batch (Ctrl-C, a kill, a
    crash) left the accessions ENA had given only in the log. It is now rewritten whole (a .tmp, then
    os.replace) as each accession arrives."""

    HEADER = "SampleAlias\tSampleAccession\tRunAccession\tExperimentAccession\n"

    def test_a_stop_during_an_upload_keeps_the_accessions_so_far(self):
        for name in ("s1", "s2", "s3"):
            self.reads_row(name)

        class Interrupted(dp.ToolRunner):
            def run(self, *args, **kwargs):
                if "s2_manifestFile.txt" in args:
                    raise KeyboardInterrupt
                return super().run(*args, **kwargs)
        old = dp.ToolRunner
        dp.ToolRunner = Interrupted
        self.addCleanup(setattr, dp, "ToolRunner", old)
        with self.assertRaises(KeyboardInterrupt):
            self.run_batch([self.pair("s1"), self.pair("s2"), self.pair("s3")])
        self.assertEqual(self.read("accessionNumbersTable.txt"),
                         self.HEADER + "s1\tERS9\tERR0001\tERX0001\ns2\tERS9\t\t\n")

    def test_the_sample_accession_is_on_disk_before_its_upload(self):
        self.reads_row("s1")
        os.environ["STUB_TABLE"] = os.path.join(self.dir, "seen.txt")
        self.run_batch([self.pair("s1")])
        with open(os.environ["STUB_TABLE"]) as fh:
            self.assertEqual(fh.read(), self.HEADER + "s1\tERS9\t\t\n")

    def test_a_registered_sample_is_on_disk_before_its_upload(self):
        self.reads_row("s1")
        with open(self.samples, "a") as fh:
            fh.write("s1\tC\tT\t10359\tHCMV\tUnited Kingdom\thuman\tsick\tblood\tF\tHomo sapiens\tme\tus\ti1\t2019-03-15\n")
        os.environ["STUB_TABLE"] = os.path.join(self.dir, "seen.txt")
        self.run_batch([self.pair("s1")], new_samples=True)
        with open(os.environ["STUB_TABLE"]) as fh:
            self.assertEqual(fh.read(), self.HEADER + "s1\tERS0001\t\t\n")

    def registered(self, name):
        """A sample table row for `name`, so it can be registered (new samples)."""
        with open(self.samples, "a") as fh:
            fh.write("%s\tC\tT\t10359\tHCMV\tUnited Kingdom\thuman\tsick\tblood\tF\tHomo sapiens\tme\tus\ti1\t"
                     "2019-03-15\n" % name)

    def test_a_stop_in_the_pause_after_registration_keeps_the_sample_accession(self):   # #347
        self.reads_row("s1")
        self.registered("s1")

        def stopped(seconds):
            raise KeyboardInterrupt
        with mock.patch.object(dp.time, "sleep", stopped):
            with self.assertRaises(KeyboardInterrupt):
                self.run_batch([self.pair("s1")], new_samples=True)
        self.assertEqual(self.read("accessionNumbersTable.txt"), self.HEADER + "s1\tERS0001\t\t\n")

    def test_a_registered_sample_whose_reads_row_is_gone_keeps_its_accession(self):   # #347
        # The tables are checked before anything is sent (#351); here the reads table is edited while
        # the batch runs, so s2's row is gone by the time it is looked for.
        for name in ("s1", "s2"):
            self.reads_row(name)
            self.registered(name)

        def on_sample(pair):
            if pair == self.pair("s2"):
                with open(self.reads) as fh:
                    rows = [row for row in fh if "\ts2\t" not in row]
                with open(self.reads, "w") as fh:
                    fh.writelines(rows)
        with mock.patch.object(dp.time, "sleep", lambda seconds: None):
            results = self.run_batch([self.pair("s1"), self.pair("s2")], on_sample=on_sample, new_samples=True)
        self.assertEqual([(r.name, r.ok, r.stage) for r in results],
                         [("s1", True, None), ("s2", False, "reads submission")])
        self.assertEqual(self.read("accessionNumbersTable.txt"),
                         self.HEADER + "s1\tERS0001\tERR0001\tERX0001\ns2\tERS0001\t\t\n")

    def test_a_finished_batch_leaves_no_tmp(self):
        self.reads_row("s1")
        self.run_batch([self.pair("s1")])
        self.assertEqual([f for f in os.listdir(self.batch_dir) if f.endswith(".tmp")], [])


class TheInputsAreCheckedFirst(Install):
    """Today's six checks (#137 decision 5), in today's order, with today's texts."""

    def setUp(self):
        super().setUp()
        self.reads_row("s1")   # the tables' own checks are in test_ena_table_checks (#351)

    def problems(self, pairs=None, **overrides):
        pairs = [self.pair("s1")] if pairs is None else pairs
        return [p.text for p in dp.check_inputs(pairs, self.settings(**overrides))]

    def test_good_inputs(self):
        self.assertEqual(self.problems(), [])

    def test_each_check_in_order(self):
        self.assertEqual(self.problems(pairs=[], batch_dir="", new_project=True, project_table="", new_samples=True,
                                       sample_table="", reads_table="", username="", password=""), [
            "No fastq files has been selected.",
            "An output folder should be selected.",
            "A valid project info table should be provided",
            "A valid sample info table should be provided",
            "A valid reads info table should be provided",
            "A valid ENA username was not provided",
            "A valid ENA password was not provided"])

    def test_a_blank_output_folder_is_no_folder(self):
        # #163: the window wrote into the folder GRACy was started from; now a folder must be chosen.
        for blank in ("", "   "):
            with self.subTest(batch_dir=blank):
                self.assertEqual(self.problems(batch_dir=blank), ["An output folder should be selected."])
        self.assertEqual(dp.check_inputs([self.pair("s1")], self.settings(batch_dir=""))[0].detail,
                         "You should open the folder where all the produced output files will be saved")

    def test_a_folder_that_already_holds_a_submission_is_refused(self):
        # #163: a re-run overwrote the last submission's table and receipts, which can't be made again.
        for name in ("accessionNumbersTable.txt", "projectReceipt", "s1_sampleReceipt.txt", "s1_fastqReceipt.txt",
                     "sampleReceipt.txt", "fastqReceipt"):
            with self.subTest(name=name):
                folder = os.path.join(self.dir, "held_" + name)
                os.mkdir(folder)
                open(os.path.join(folder, name), "w").close()
                problems = dp.check_inputs([self.pair("s1")], self.settings(batch_dir=folder))
                self.assertEqual([(p.text, p.detail) for p in problems], [(
                    "This folder already holds an ENA submission's records.",
                    "%s holds %s.\nChoose an empty folder, or move them first." % (folder, name))])
        for ok in (self.batch_dir, os.path.join(self.dir, "not_made_yet")):   # empty, or made by the run
            with self.subTest(batch_dir=ok):
                self.assertEqual(self.problems(batch_dir=ok), [])

    def test_the_tables_are_needed_only_for_what_is_created(self):
        self.assertEqual(self.problems(new_project=False, project_table="", new_samples=False, sample_table=""), [])

    def test_the_details(self):
        problems = dp.check_inputs([], self.settings(username=""))
        self.assertEqual([p.detail for p in problems], [
            "You should select at least one paired end reads dataset to submit to ENA\n ",
            "You should insert your ENA username and password (see manual) "])

    def test_submit_batch_raises_before_anything_runs_or_is_written(self):
        with self.assertRaises(ValueError) as caught:
            self.run_batch([], password="")
        self.assertIn("No fastq files", str(caught.exception))
        self.assertIn("password", str(caught.exception))
        self.assertNotIn(PASSWORD, str(caught.exception))
        self.assertEqual(os.listdir(self.batch_dir), [])
        self.assertEqual(self.lines, [])


if __name__ == "__main__":
    unittest.main()
