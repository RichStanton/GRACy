"""Tests for per-sample batch reporting (src/scripts/utils/batch.py), #12 / ADR-0004 decisions 2-4.

A batch runs its samples one after another; a failed sample is recorded and the batch carries
on. These tests cover the parts that are plain Python: the FAILED marker text and the
end-of-batch summary (shown in a dialog and written to batch_summary.txt).
"""

import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import batch       # noqa: E402
import toolrunner  # noqa: E402


def tool_error():
    return toolrunner.ToolError("bowtie2", ["/g/src/condaTools/bin/bowtie2", "-x", "idx"], 1,
                                "Error: index file idx.1.bt2 is corrupt")


class TestFailureMarker(unittest.TestCase):

    def test_tool_failure_marker_names_stage_tool_exit_code_and_command(self):
        text = batch.failure_text("1 (clean reads)", tool_error())
        self.assertIn("stage: 1 (clean reads)", text)
        self.assertIn("tool: bowtie2", text)
        self.assertIn("exit code: 1", text)
        self.assertIn("bowtie2 -x idx", text)
        self.assertIn("index file idx.1.bt2 is corrupt", text)

    def test_other_errors_record_type_and_message(self):
        text = batch.failure_text("2 (de novo assembly)", FileNotFoundError("scaffolds.fasta"))
        self.assertIn("stage: 2 (de novo assembly)", text)
        self.assertIn("error: FileNotFoundError: scaffolds.fasta", text)

    def test_one_line_reason(self):
        self.assertEqual(batch.short_reason(tool_error()), "bowtie2 exited 1")
        self.assertEqual(batch.short_reason(ValueError("bad conf line")),
                         "ValueError: bad conf line")


class TestBatchSummary(unittest.TestCase):

    def test_summary_counts_and_lists_failures_with_stage_and_log(self):
        results = [
            batch.SampleResult("sampleA", ok=True),
            batch.SampleResult("sampleC", ok=False, stage="1 (clean reads)",
                               reason="bowtie2 exited 1", marker="sampleC/FAILED"),
            batch.SampleResult("sampleD", ok=True),
        ]
        text = batch.format_summary(results)
        self.assertIn("2 of 3 samples completed", text)
        self.assertIn("sampleC: bowtie2 exited 1 in stage 1 (clean reads)", text)
        self.assertIn("sampleC/FAILED", text)
        self.assertNotIn("sampleA:", text)

    def test_failure_before_the_sample_folder_exists_says_there_is_no_marker(self):
        text = batch.format_summary([batch.SampleResult(
            "bad.conf", ok=False, stage="setup", reason="IndexError: list index out of range")])
        self.assertIn("bad.conf: IndexError: list index out of range in stage setup", text)
        self.assertIn("no FAILED marker", text)

    def test_all_succeeded(self):
        text = batch.format_summary([batch.SampleResult("merlin", ok=True)])
        self.assertIn("1 of 1 samples completed", text)
        self.assertNotIn("Failed", text)

    # #123: with no warnings the summary must read exactly as before; every module but assembly
    # never adds warnings, so this is what they all still show.
    def test_without_warnings_all_ok_reads_exactly_as_before(self):
        text = batch.format_summary([batch.SampleResult("a", ok=True), batch.SampleResult("b", ok=True)])
        self.assertEqual(text, "2 of 2 samples completed.\n")

    def test_without_warnings_some_failed_reads_exactly_as_before(self):
        text = batch.format_summary([
            batch.SampleResult("a", ok=True),
            batch.SampleResult("b", ok=False, stage="1 (clean reads)", reason="bowtie2 exited 1", marker="/r/b/FAILED")])
        self.assertEqual(text, "1 of 2 samples completed.\nFailed:\n"
                               "  b: bowtie2 exited 1 in stage 1 (clean reads) (see /r/b/FAILED)\n")

    def test_without_warnings_all_failed_reads_exactly_as_before(self):
        text = batch.format_summary([
            batch.SampleResult("a", ok=False, stage="setup", reason="ValueError: x"),
            batch.SampleResult("b", ok=False, stage="2 (de novo assembly)", reason="spades.py exited 1",
                               marker="/r/b/FAILED")])
        self.assertEqual(text, "0 of 2 samples completed.\nFailed:\n"
                               "  a: ValueError: x in stage setup (no FAILED marker: see the terminal)\n"
                               "  b: spades.py exited 1 in stage 2 (de novo assembly) (see /r/b/FAILED)\n")

    def test_a_sample_with_warnings_is_listed_after_the_failures(self):
        text = batch.format_summary([
            batch.SampleResult("badsample", ok=False, stage="input check", reason="ValueError: x",
                               marker="/run/badsample/FAILED"),
            batch.SampleResult("merlin", ok=True, log="/run/merlin/logFile.log",
                               warnings=["2 gaps left open", "5' missing end, about 2,500 bp",
                                         "3' end not checked"]),
            batch.SampleResult("other", ok=True, log="/run/other/logFile.log"),
        ])
        self.assertEqual(text, "2 of 3 samples completed, 1 with warnings.\n"
                               "Failed:\n"
                               "  badsample: ValueError: x in stage input check (see /run/badsample/FAILED)\n"
                               "Completed with warnings:\n"
                               "  merlin: 2 gaps left open; 5' missing end, about 2,500 bp; 3' end not checked"
                               " (see /run/merlin/logFile.log)\n")

    def test_warnings_without_failures(self):
        text = batch.format_summary([
            batch.SampleResult("a", ok=True, log="/r/a/logFile.log", warnings=["1 gap left open"]),
            batch.SampleResult("b", ok=True, log="/r/b/logFile.log", warnings=["3' end not checked"])])
        self.assertEqual(text, "2 of 2 samples completed, 2 with warnings.\n"
                               "Completed with warnings:\n"
                               "  a: 1 gap left open (see /r/a/logFile.log)\n"
                               "  b: 3' end not checked (see /r/b/logFile.log)\n")

    def test_all_clean_only_when_every_sample_completed_without_warnings(self):
        ok = batch.SampleResult("a", ok=True)
        warned = batch.SampleResult("b", ok=True, warnings=["1 gap left open"])
        failed = batch.SampleResult("c", ok=False, stage="setup", reason="x")
        self.assertTrue(batch.all_clean([ok]))
        self.assertTrue(batch.all_clean([ok, batch.SampleResult("d", ok=True, warnings=[])]))
        self.assertFalse(batch.all_clean([ok, warned]))
        self.assertFalse(batch.all_clean([ok, failed]))

    def test_a_context_starts_with_no_warnings(self):
        self.assertEqual(batch.SampleContext("x.conf").warnings, [])

    def test_summary_file_is_written_to_the_working_folder(self):
        work = tempfile.mkdtemp(prefix="batch_")
        self.addCleanup(shutil.rmtree, work)
        path = batch.write_summary(work, [batch.SampleResult("merlin", ok=True)])
        self.assertEqual(path, os.path.join(work, "batch_summary.txt"))
        with open(path) as fh:
            self.assertIn("1 of 1 samples completed", fh.read())


class TestRecordSuccess(unittest.TestCase):
    """#123: a completed sample's result carries its warnings and where its log is."""

    def setUp(self):
        self.sample_dir = tempfile.mkdtemp(prefix="sample_")
        self.addCleanup(shutil.rmtree, self.sample_dir)
        self.cwd = os.getcwd()
        self.addCleanup(os.chdir, self.cwd)

    def test_carries_the_warnings_and_the_log_s_full_path(self):
        ctx = batch.SampleContext("merlin.conf")
        ctx.name = "merlin"
        os.chdir(self.sample_dir)                      # the module opens logFile.log from here
        ctx.sample_dir = os.getcwd()
        ctx.logFile = open("logFile.log", "w")
        ctx.files.append(ctx.logFile)
        os.chdir(self.cwd)                              # ...and has moved on by the time it ends
        ctx.warnings += ["1 gap left open", "5' missing end, about 2,500 bp"]
        result = batch.record_success(ctx)
        ctx.close()
        self.assertTrue(result.ok)
        self.assertEqual(result.name, "merlin")
        self.assertEqual(result.warnings, ["1 gap left open", "5' missing end, about 2,500 bp"])
        self.assertEqual(result.log, os.path.join(self.sample_dir, "logFile.log"))

    def test_no_warnings(self):
        ctx = batch.SampleContext("a.conf")
        result = batch.record_success(ctx)
        self.assertTrue(result.ok)
        self.assertEqual(result.warnings, [])
        self.assertTrue(batch.all_clean([result]))

    def test_the_genome_the_run_delivered(self):
        # Set by stage 6 when it delivers the genome to the batch folder (#14).
        ctx = batch.SampleContext("a.conf")
        ctx.genome = "/batch/merlin_genome.fasta"
        self.assertEqual(batch.record_success(ctx).genome, "/batch/merlin_genome.fasta")

    def test_no_genome_when_none_was_delivered(self):
        # Stage 6 off: the sample completes but this run delivers no genome.
        self.assertIsNone(batch.record_success(batch.SampleContext("a.conf")).genome)


class TestRecordFailure(unittest.TestCase):

    def setUp(self):
        self.sample_dir = tempfile.mkdtemp(prefix="sample_")
        self.addCleanup(shutil.rmtree, self.sample_dir)

    def test_tool_failure_writes_marker_logs_and_closes_files(self):
        ctx = batch.SampleContext("s1.conf")
        ctx.name, ctx.sample_dir, ctx.stage = "s1", self.sample_dir, "1 (clean reads)"
        ctx.logFile = open(os.path.join(self.sample_dir, "logFile.log"), "w")
        ctx.files.append(ctx.logFile)
        result = batch.record_failure(ctx, tool_error(), "Traceback ...\nToolError: bowtie2")
        ctx.close()
        self.assertFalse(result.ok)
        self.assertEqual((result.name, result.stage, result.reason),
                         ("s1", "1 (clean reads)", "bowtie2 exited 1"))
        marker = os.path.join(self.sample_dir, "FAILED")
        self.assertEqual(result.marker, marker)
        with open(marker) as fh:
            self.assertIn("tool: bowtie2", fh.read())
        with open(os.path.join(self.sample_dir, "logFile.log")) as fh:
            self.assertIn("Traceback ...", fh.read())
        self.assertTrue(ctx.logFile.closed)

    def test_failure_before_the_sample_folder_exists_has_no_marker(self):
        ctx = batch.SampleContext("bad.conf")
        result = batch.record_failure(ctx, IndexError("list index out of range"), "Traceback ...")
        self.assertEqual((result.name, result.stage, result.marker), ("bad.conf", "setup", None))

    def test_modules_with_one_shared_output_folder_name_the_marker_per_sample(self):
        """#47: genotyping writes every sample's files into one output folder, so its marker is
        <sample>_FAILED there instead of FAILED in a per-sample folder."""
        ctx = batch.SampleContext("merlin")
        ctx.sample_dir, ctx.marker_name = self.sample_dir, "merlin_1_FAILED"
        result = batch.record_failure(ctx, tool_error(), "Traceback ...")
        self.assertEqual(result.marker, os.path.join(self.sample_dir, "merlin_1_FAILED"))
        self.assertTrue(os.path.isfile(result.marker))
        self.assertFalse(os.path.exists(os.path.join(self.sample_dir, "FAILED")))


if __name__ == "__main__":
    unittest.main()
