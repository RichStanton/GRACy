"""Assembly stage 1's quality filtering as a function (#106): src/scripts/utils/qualityfilter.py.

Stage 1 used to write `qualityFiltering.conf` (a second conf format, read back by line position) and
run `runQualityFiltering.py` on it, only to pass six numbers between two scripts. Now stage 1 calls
`quality_filter(config, read1, read2, name, runner)` with the checked AssemblyConfig (#15). The
commands are the ones the script ran, so the golden smoke tests are unchanged.

Real processes, no mocks: fake tools in a throwaway install record their arguments.
"""

import dataclasses
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_toolrunner import RunnerTestCase, toolrunner, REPO  # noqa: E402

sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
import assemblyconf  # noqa: E402
import qualityfilter  # noqa: E402

TOOLS = {"prinseq-lite.pl": ("conda", "prinseq-lite.pl"), "python3": ("conda", "python")}

# The template's settings (data/assembly.conf): 28, 7, 28, 30, 5, 50.
CONFIG = assemblyconf.AssemblyConfig(
    project_name="s1", read1="/r/s1_1.fastq", read2="/r/s1_2.fastq", quality_filter=True,
    denovo_assembly=True, scaffolding=True, first_consensus=True, refine_assembly=True,
    second_consensus=True, min_qual_mean=28, trim_left=7, trim_qual_right=28, trim_qual_window=30,
    trim_qual_step=5, min_len=50)


class QualityFilterTestCase(RunnerTestCase):

    def setUp(self):
        super().setUp()
        self.calls = os.path.join(self.work, "calls.txt")
        record = 'echo "%s $*" >> ' + self.calls
        self.inst.tool("conda", "prinseq-lite.pl", record % "prinseq-lite.pl")
        self.inst.tool("conda", "python", record % "python")
        self.cwd = os.getcwd()
        os.chdir(self.work)
        self.addCleanup(os.chdir, self.cwd)

    def filter(self, config=CONFIG):
        quiet = type("QuietLog", (), {"record": lambda self, *a, **k: None})()   # keep fake stderr out of test output
        qualityfilter.quality_filter(config, config.read1, config.read2, "s1", self.runner(TOOLS, log=quiet))

    def recorded(self):
        with open(self.calls) as fh:
            return [l.split() for l in fh.read().splitlines()]


class SameCommandsAsTheScript(QualityFilterTestCase):

    def test_each_mate_is_filtered_then_the_mates_are_merged(self):
        self.filter()
        settings = ["-min_qual_mean", "28", "-trim_left", "7", "-trim_qual_right", "28",
                    "-trim_qual_type", "mean", "-trim_qual_window", "30", "-trim_qual_step", "5",
                    "-min_len", "50"]
        self.assertEqual(self.recorded(), [
            ["prinseq-lite.pl", "-fastq", "/r/s1_1.fastq", "-out_format", "3"] + settings
            + ["-out_good", "s1_hq_1", "-out_bad", "badReads1"],
            ["prinseq-lite.pl", "-fastq", "/r/s1_2.fastq", "-out_format", "3"] + settings
            + ["-out_good", "s1_hq_2", "-out_bad", "badReads2"],
            ["python", self.inst.dir + "src/scripts/assembly/utils/mergeQualFilteredMates.py",
             "s1_hq_1.fastq", "s1_hq_2.fastq"]])

    def test_prinseq_output_goes_to_each_mates_stats_file(self):
        self.filter()
        self.assertTrue(os.path.exists("s1_hq_1_filterStats.txt"))
        self.assertTrue(os.path.exists("s1_hq_2_filterStats.txt"))


class SkippedTrims(QualityFilterTestCase):
    """A trim set to `no` in the conf (None in the config) gives prinseq no option for it."""

    def prinseq_args(self, **skipped):
        self.filter(dataclasses.replace(CONFIG, **skipped))
        return self.recorded()[0]

    def test_each_skipped_trim_leaves_its_option_out(self):
        for field, option in (("trim_left", "-trim_left"), ("trim_qual_right", "-trim_qual_right"),
                              ("trim_qual_window", "-trim_qual_window"),
                              ("trim_qual_step", "-trim_qual_step"), ("min_len", "-min_len")):
            with self.subTest(field):
                os.remove(self.calls) if os.path.exists(self.calls) else None
                args = self.prinseq_args(**{field: None})
                self.assertNotIn(option, args)
                self.assertNotIn("None", args)

    def test_trim_qual_type_goes_with_trim_qual_right(self):
        self.assertNotIn("-trim_qual_type", self.prinseq_args(trim_qual_right=None))

    def test_all_trims_skipped_leaves_only_the_mean_quality_filter(self):
        args = self.prinseq_args(trim_left=None, trim_qual_right=None, trim_qual_window=None,
                                 trim_qual_step=None, min_len=None)
        self.assertEqual(args, ["prinseq-lite.pl", "-fastq", "/r/s1_1.fastq", "-out_format", "3",
                                "-min_qual_mean", "28", "-out_good", "s1_hq_1", "-out_bad", "badReads1"])


class PrinseqFailureFailsTheSample(QualityFilterTestCase):
    """A failed prinseq raises ToolError naming prinseq itself (it used to name
    `python3 runQualityFiltering.py`), and the mates are not merged."""

    def assert_fails_naming_prinseq(self, script):
        self.inst.tool("conda", "prinseq-lite.pl", script)
        with self.assertRaises(toolrunner.ToolError) as ctx:
            self.filter()
        self.assertEqual(ctx.exception.tool, "prinseq-lite.pl")
        self.assertFalse(os.path.exists(self.calls) and "python" in open(self.calls).read(),
                         "the mates were merged after prinseq failed")

    def test_nonzero_exit(self):
        self.assert_fails_naming_prinseq('echo "prinseq: cannot read input" >&2; exit 2')

    def test_error_line_with_exit_zero(self):
        # #52: prinseq exits 0 on bad input but prints an ERROR: line.
        self.assert_fails_naming_prinseq(
            'echo "ERROR: The number of bases and quality scores are not the same" >&2; exit 0')


class StageOneWiring(unittest.TestCase):
    """Stage 1 calls quality_filter with the checked config; no qualityFiltering.conf is written.

    Source-level: stage 1 needs prinseq. Since #14 it's in the headless pipeline; the window must
    not write the conf either. The end-to-end check is the assembly golden smoke test."""

    def setUp(self):
        with open(os.path.join(REPO, "src", "scripts", "utils", "assemblypipeline.py")) as fh:
            self.src = fh.read()
        with open(os.path.join(REPO, "src", "scripts", "assembly", "assemblyQt.py")) as fh:
            self.window = fh.read()

    def test_stage_one_calls_quality_filter_with_the_config(self):
        self.assertIn("import qualityfilter", self.src)
        self.assertIn("qualityfilter.quality_filter(config, read1, read2, projectName, runner)", self.src)

    def test_no_quality_filtering_conf_is_written_or_run(self):
        for src in (self.src, self.window):
            self.assertNotIn("qualityFiltering.conf", src)
            self.assertNotIn("runQualityFiltering", src)

    def test_the_script_and_its_conf_writer_are_gone(self):
        self.assertFalse(os.path.exists(os.path.join(
            REPO, "src", "scripts", "assembly", "utils", "runQualityFiltering.py")))
        self.assertFalse(hasattr(assemblyconf, "filter_lines"))


if __name__ == "__main__":
    unittest.main()
