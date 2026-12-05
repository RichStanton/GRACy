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
    return toolrunner.ToolError("bowtie2", ["/g/src/conda/bin/bowtie2", "-x", "idx"], 1,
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

    def test_summary_file_is_written_to_the_working_folder(self):
        work = tempfile.mkdtemp(prefix="batch_")
        self.addCleanup(shutil.rmtree, work)
        path = batch.write_summary(work, [batch.SampleResult("merlin", ok=True)])
        self.assertEqual(path, os.path.join(work, "batch_summary.txt"))
        with open(path) as fh:
            self.assertIn("1 of 1 samples completed", fh.read())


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
