"""prinseq exits 0 when it fails, so the runner also reads its stderr (#52, ADR-0004 addendum).

prinseq-lite 0.20.4 (the last release) ends every error with `exit(0)` (printError). On a FASTQ with
a malformed record part-way through it prints `ERROR: The number of bases and quality scores are not
the same ...`, keeps only the reads before that record, and exits 0. The runner relies on exit
codes, so the sample carried on with a silently reduced read set.

Narrow by design: only tools listed in toolrunner.STDERR_FAILURES get their stderr checked, for a
line starting `ERROR:`.

- Fake tools (real processes, like test_toolrunner.py), no deps.
- RealPrinseq: the bundled prinseq-lite.pl on a FASTQ broken at read 601 of 1,000. Skipped where
  the toolchain isn't installed (CI).
"""

import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
sys.path.insert(0, os.path.join(REPO, "tests"))

import batch       # noqa: E402
import toolrunner  # noqa: E402
from test_toolrunner import RunnerTestCase  # noqa: E402

PRINSEQ_ERROR = ('echo "Input and filter stats:" >&2\n'
                 'printf "\\nERROR: The number of bases and quality scores are not the same for sequence \\"r601\\".\\n'
                 '\\nTry \'perl prinseq-lite.pl -h\' for more information.\\nExit program.\\n" >&2\nexit 0')


class StderrFailures(RunnerTestCase):

    def test_prinseq_error_line_raises_even_with_exit_0(self):
        self.inst.tool("condaTools", "prinseq-lite.pl", PRINSEQ_ERROR)
        r = self.runner({"prinseq-lite.pl": ("condaTools", "prinseq-lite.pl")})
        with self.assertRaises(toolrunner.ToolError) as ctx:
            r.run("prinseq-lite.pl", "-fastq", "x.fq")
        err = ctx.exception
        self.assertEqual(err.tool, "prinseq-lite.pl")
        self.assertEqual(err.returncode, 0)
        self.assertIn("number of bases and quality scores are not the same", err.stderr_tail)
        self.assertEqual(err.stderr_failure,
                         'ERROR: The number of bases and quality scores are not the same for sequence "r601".')
        self.assertIn("exit 0, but it reported an error", str(err))

    def test_summary_and_marker_say_it_reported_an_error(self):
        self.inst.tool("condaTools", "prinseq-lite.pl", PRINSEQ_ERROR)
        with self.assertRaises(toolrunner.ToolError) as ctx:
            self.runner({"prinseq-lite.pl": ("condaTools", "prinseq-lite.pl")}).run("prinseq-lite.pl")
        self.assertEqual(batch.short_reason(ctx.exception), "prinseq-lite.pl reported an error (exit 0)")
        self.assertIn("ERROR: The number of bases", batch.failure_text("1 (clean reads)", ctx.exception))

    def test_clean_prinseq_run_passes(self):
        self.inst.tool("condaTools", "prinseq-lite.pl",
                       'echo "Input and filter stats:" >&2\necho "WARNING: no reads matched" >&2\nexit 0')
        self.runner({"prinseq-lite.pl": ("condaTools", "prinseq-lite.pl")}).run("prinseq-lite.pl")

    def test_error_text_not_at_line_start_passes(self):
        self.inst.tool("condaTools", "prinseq-lite.pl", 'echo "read id: ERROR: in name" >&2\nexit 0')
        self.runner({"prinseq-lite.pl": ("condaTools", "prinseq-lite.pl")}).run("prinseq-lite.pl")

    def test_other_tools_are_judged_by_exit_code_only(self):
        self.inst.tool("condaTools", "samtools", PRINSEQ_ERROR.replace("prinseq-lite.pl", "samtools"))
        self.runner({"samtools": ("condaTools", "samtools")}).run("samtools")

    def test_applies_to_a_pipeline_stage(self):
        self.inst.tool("condaTools", "prinseq-lite.pl", 'echo "@r"\n' + PRINSEQ_ERROR)
        self.inst.tool("condaTools", "counter", "wc -l")
        tools = {"prinseq-lite.pl": ("condaTools", "prinseq-lite.pl"), "counter": ("condaTools", "counter")}
        with self.assertRaises(toolrunner.ToolError) as ctx:
            self.runner(tools).run_pipeline(["prinseq-lite.pl"], ["counter"], stdout=os.path.join(self.work, "n"))
        self.assertEqual(ctx.exception.tool, "prinseq-lite.pl")

    def test_only_prinseq_has_a_pattern(self):
        self.assertEqual(sorted(toolrunner.STDERR_FAILURES), ["prinseq-lite.pl"])


# Where the runner runs it (condaCurrent since #200): a fixed condaTools path skipped on a fresh install (#61).
PRINSEQ = os.path.join(REPO, "src", toolrunner.TOOLS["prinseq-lite.pl"][0], "bin", "prinseq-lite.pl")


@unittest.skipUnless(os.path.isfile(PRINSEQ), "prinseq not installed (%s)" % PRINSEQ)
class RealPrinseq(unittest.TestCase):

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="prinseq52_")
        self.addCleanup(shutil.rmtree, self.d)

    def fastq(self, broken_at=None, n=1000):
        path = os.path.join(self.d, "reads.fq")
        with open(path, "w") as fh:
            for i in range(n):
                seq = "ACGT" * 25
                qual = "I" * (90 if i == broken_at else 100)
                fh.write("@r%d\n%s\n+\n%s\n" % (i + 1, seq, qual))
        return path

    def run_prinseq(self, path):
        r = toolrunner.ToolRunner(REPO + "/")
        return r.run("prinseq-lite.pl", "-fastq", path, "-out_format", "3", "-min_qual_mean", "20",
                     "-out_good", os.path.join(self.d, "good"), "-out_bad", "null")

    def test_record_broken_part_way_fails_the_run(self):
        with self.assertRaises(toolrunner.ToolError) as ctx:
            self.run_prinseq(self.fastq(broken_at=600))
        self.assertEqual(ctx.exception.returncode, 0)
        self.assertIn('"r601"', ctx.exception.stderr_failure)

    def test_good_reads_pass(self):
        self.run_prinseq(self.fastq())
        with open(os.path.join(self.d, "good.fastq")) as fh:
            self.assertEqual(sum(1 for _ in fh) // 4, 1000)


if __name__ == "__main__":
    unittest.main()
