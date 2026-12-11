"""Fast guard for the issue-#11 end-to-end smoke harness.

The heavy work — actually running bowtie2/SPAdes/samtools on testDataset — lives in
tests/harness/smoke_assembly.py and is run manually (it needs the toolchain and minutes).
This unittest is the cheap counterpart: it imports the harness's *pure* checks and proves
they accept a plausible genome and reject the ways a run can go wrong (empty, truncated,
garbage bases, all-N, golden mismatch). If someone weakens those checks, this goes red in
under a second — no toolchain required.

Issue: #11 — End-to-end smoke test on testDataset/ + CI (safety net).
"""
import importlib.util
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HARNESS = REPO / "tests" / "harness" / "smoke_assembly.py"


def _load_harness():
    # Import by path — the pure checks have no PyQt import at module top, so this works on a
    # plain python3 without the toolchain. (PyQt is imported lazily inside run_pipeline.)
    spec = importlib.util.spec_from_file_location("smoke_assembly", str(HARNESS))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class SmokeHarnessWiring(unittest.TestCase):
    def test_harness_files_exist(self):
        self.assertTrue(HARNESS.is_file(), "smoke_assembly.py missing")
        self.assertTrue((REPO / "tests" / "harness" / "smoke_assembly.sh").is_file(),
                        "smoke_assembly.sh wrapper missing")
        self.assertTrue((REPO / "tests" / "fixtures" / "smoke_assembly.conf.template").is_file(),
                        "conf template missing")

    def test_conf_template_points_at_testdataset_reads(self):
        tmpl = (REPO / "tests" / "fixtures" / "smoke_assembly.conf.template").read_text()
        self.assertIn("@READS@/merlin_1.fastq", tmpl)
        self.assertIn("Project_name\tmerlin", tmpl,
                      "Project_name must stay 'merlin' — the harness derives the output path from it")


class PlausibilityChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.h = _load_harness()

    def test_plausible_genome_passes(self):
        good = "ACGT" * (self.h.MIN_PLAUSIBLE_LEN // 4 + 100)
        self.assertEqual(self.h.check_plausible(good), [])

    def test_empty_is_rejected(self):
        self.assertEqual(self.h.check_plausible(""), ["genome is empty"])

    def test_truncated_is_rejected(self):
        problems = self.h.check_plausible("ACGT" * 100)   # ~400 bp, far below the floor
        self.assertTrue(any("too short" in p for p in problems), problems)

    def test_non_dna_is_rejected(self):
        garbage = ("ACGTX" * (self.h.MIN_PLAUSIBLE_LEN // 5 + 100))
        problems = self.h.check_plausible(garbage)
        self.assertTrue(any("non-DNA" in p for p in problems), problems)

    def test_all_n_is_rejected(self):
        alln = "N" * (self.h.MIN_PLAUSIBLE_LEN + 100)
        problems = self.h.check_plausible(alln)
        self.assertTrue(any("too many Ns" in p for p in problems), problems)

    def test_fingerprint_is_case_insensitive(self):
        self.assertEqual(self.h.fingerprint("ACGTACGT")["sha256"],
                         self.h.fingerprint("acgtacgt")["sha256"])

    def test_read_fasta_concatenates_records(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".fasta", delete=False) as fh:
            fh.write(">rec1\nACGT\nACGT\n>rec2\nTTTT\n")
            path = fh.name
        self.assertEqual(self.h.read_fasta_seq(path), "ACGTACGTTTTT")

    def test_golden_comparison_matches_and_differs(self):
        import tempfile
        seq = "ACGT" * 1000
        fp = self.h.fingerprint(seq)
        with tempfile.NamedTemporaryFile("w", suffix=".fp", delete=False) as fh:
            fh.write(self.h.format_fingerprint(fp))
            golden = fh.name
        ok, _ = self.h.compare_to_golden(seq, golden)
        self.assertTrue(ok, "identical sequence must match its own golden")
        bad, _ = self.h.compare_to_golden("TTTT" * 1000, golden)
        self.assertFalse(bad, "a different sequence must not match the golden")


class RunDirSelection(unittest.TestCase):
    """Where a smoke run writes its outputs (#11 harness bugs found 2026-11-28)."""

    def setUp(self):
        import tempfile
        self.h = _load_harness()
        self.root = Path(tempfile.mkdtemp(prefix="smoke_rundir_"))

    def tearDown(self):
        import shutil
        shutil.rmtree(str(self.root))

    def test_relative_run_dir_is_made_absolute(self):
        # The pipeline chdirs into the conf's directory and reopens the conf by its path, so a
        # relative --run-dir failed at once with "No such file or directory: .../merlin.conf".
        import os
        prev = os.getcwd()
        os.chdir(str(self.root))
        try:
            run_dir = self.h.resolve_run_dir(Path("rel/run"), results_root=self.root)
        finally:
            os.chdir(prev)
        self.assertTrue(run_dir.is_absolute(), run_dir)
        self.assertEqual(run_dir, (self.root / "rel" / "run").resolve())
        self.assertTrue(run_dir.is_dir(), "run dir must exist before the pipeline starts")

    def test_default_run_dir_is_fresh_each_time(self):
        # With no --run-dir every run reused tests/_results/smoke_assembly, so a run could pick
        # up a previous run's intermediate files, despite the help text promising "a fresh dir".
        (self.root / "smoke_assembly").mkdir()
        (self.root / "smoke_assembly" / "stale.fasta").write_text(">old\nACGT\n")
        first = self.h.resolve_run_dir(None, results_root=self.root)
        second = self.h.resolve_run_dir(None, results_root=self.root)
        self.assertNotEqual(first, second, "two runs must not share a run dir")
        for run_dir in (first, second):
            self.assertEqual(run_dir.parent, self.root.resolve(), run_dir)
            self.assertTrue(run_dir.is_dir(), run_dir)
            self.assertEqual(list(run_dir.iterdir()), [], "default run dir must start empty")


class FailingSampleMode(unittest.TestCase):
    """--with-failing-genome (#12, ADR-0004): a two-sample batch where sample 1 must fail."""

    def setUp(self):
        import tempfile
        self.h = _load_harness()
        self.run_dir = Path(tempfile.mkdtemp(prefix="smoke_fail_"))

    def tearDown(self):
        import shutil
        shutil.rmtree(str(self.run_dir))

    def test_failing_sample_has_reads_truncated_inside_their_first_record(self):
        conf = self.h.render_failing_conf(self.run_dir)
        text = conf.read_text()
        self.assertIn("Project_name\t%s\n" % self.h.FAILING_PROJECT, text)
        for mate in ("1", "2"):
            reads = self.run_dir / "failing_reads" / ("bad_%s.fastq" % mate)
            self.assertIn("%s\n" % reads, text)
            lines = reads.read_text().splitlines()
            self.assertTrue(lines[0].startswith("@"), "should start like a real FASTQ record")
            self.assertLess(len(lines), 4, "must be cut off inside the first record")

    def _lay_out(self, marker_text, summary_text, genome=False):
        bad = self.run_dir / self.h.FAILING_PROJECT
        bad.mkdir()
        if marker_text is not None:
            (bad / "FAILED").write_text(marker_text)
        (self.run_dir / "batch_summary.txt").write_text(summary_text)
        if genome:
            (self.run_dir / (self.h.FAILING_PROJECT + "_genome.fasta")).write_text(">x\nACGT\n")

    # #86: the input check catches the bad reads before any tool reads them, with its own message.
    GOOD_MARKER = ("stage: input check\nerror: FastqError: bad_1.fastq: record 1 is incomplete "
                   "(file ends before its quality line)\n")
    GOOD_SUMMARY = ("1 of 2 samples completed.\nFailed:\n  badsample: FastqError: bad_1.fastq: record 1 is "
                    "incomplete (file ends before its quality line) in stage input check (see ...)\n")

    def test_check_failover_accepts_the_expected_outcome(self):
        self._lay_out(self.GOOD_MARKER, self.GOOD_SUMMARY)
        self.assertEqual(self.h.check_failover(self.run_dir), [])

    def test_check_failover_requires_the_input_check_to_catch_the_bad_reads(self):
        """#86: before, prinseq caught them in stage 1 (its ERROR: line, #52)."""
        prinseq = "stage: 1 (clean reads)\ntool: prinseq-lite.pl\nexit code: 1\n" \
                  "stderr (last lines):\ntoolrunner.ToolError: prinseq-lite.pl failed (exit 0, but it reported an " \
                  "error: ERROR: The number of bases and quality scores are not the same for sequence \"x\".)\n"
        self._lay_out(prinseq, self.GOOD_SUMMARY)
        self.assertTrue(any("input check" in p for p in self.h.check_failover(self.run_dir)))

    def test_check_failover_rejects_missing_marker_genome_or_wrong_summary(self):
        self._lay_out(None, "2 of 2 samples completed.\n", genome=True)
        problems = " ".join(self.h.check_failover(self.run_dir))
        self.assertIn("FAILED marker", problems)
        self.assertIn("genome", problems)
        self.assertIn("1 of 2", problems)


class VariantReadsMode(unittest.TestCase):
    """--variant-reads (#44): assemble testDataset's merlinVar reads (Merlin + 4,000 SNPs), which
    exercise variant calling and consensus that the plain Merlin reads never reach."""

    def setUp(self):
        import tempfile
        self.h = _load_harness()
        self.run_dir = Path(tempfile.mkdtemp(prefix="smoke_var_"))

    def tearDown(self):
        import shutil
        shutil.rmtree(str(self.run_dir))

    def test_variant_conf_assembles_the_merlinvar_reads(self):
        text = self.h.render_conf(self.run_dir, variant_reads=True).read_text()
        self.assertIn("Read1_toAssemble\t%s/merlinVar_1.fastq\n" % self.h.READS_DIR, text)
        self.assertIn("Read2_toAssemble\t%s/merlinVar_2.fastq\n" % self.h.READS_DIR, text)
        self.assertIn("Project_name\tmerlin\n", text)

    def test_default_conf_is_unchanged(self):
        text = self.h.render_conf(self.run_dir).read_text()
        self.assertIn("Read1_toAssemble\t%s/merlin_1.fastq\n" % self.h.READS_DIR, text)

    def test_variant_golden_is_committed_and_differs_from_the_merlin_golden(self):
        var = REPO / "tests" / "expected" / "smoke_assembly_var.fingerprint"
        plain = REPO / "tests" / "expected" / "smoke_assembly.fingerprint"
        self.assertTrue(var.is_file(), "variant golden missing")
        self.assertIn("sha256=", var.read_text())
        self.assertNotEqual(var.read_text(), plain.read_text())


DRIVE_HEADLESS = r"""
import json, sys
sys.path.insert(0, %(utils)r)
import importlib.util
import shutil
import tempfile
spec = importlib.util.spec_from_file_location("smoke_assembly", %(harness)r)
h = importlib.util.module_from_spec(spec); spec.loader.exec_module(h)
import assemblypipeline, batch
from pathlib import Path
seen = {}
def fake(configs, settings, log=print, on_sample=None):
    seen["projects"] = [c.project_name for c in configs]
    seen["settings"] = [settings.threads, settings.memory_gb, settings.keep_intermediate,
                        settings.installation_directory, settings.batch_dir]
    genome = Path(settings.batch_dir) / "merlin_genome.fasta"
    genome.write_text(">g\nACGT\n")
    return [batch.SampleResult("merlin", ok=True, genome=str(genome))]
assemblypipeline.assemble_batch = fake
seen["seq"] = h.run_pipeline(Path(%(run_dir)r))
seen["qt"] = sorted(m for m in sys.modules if m.startswith("PyQt"))
print(json.dumps(seen))
"""


class DrivesThePipelineHeadless(unittest.TestCase):
    """#14: the harness calls assemblypipeline.assemble_batch itself, with no window and no Qt."""

    def test_run_pipeline_calls_assemble_batch_with_the_smoke_settings(self):
        import json
        import subprocess
        import sys
        import tempfile
        run_dir = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, run_dir)
        code = DRIVE_HEADLESS % {"utils": str(REPO / "src" / "scripts" / "utils"),
                                 "harness": str(HARNESS), "run_dir": run_dir}
        out = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        seen = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertEqual(seen["projects"], ["merlin"])
        self.assertEqual(seen["settings"], [4, 8, False, str(REPO) + "/", run_dir])
        self.assertEqual(seen["seq"], "ACGT")
        self.assertEqual(seen["qt"], [])


class IntermediateFilesCheck(unittest.TestCase):
    """#129: after a run with "Leave intermediate files: No", merlin's folder holds exactly the
    keep-list and its log says what was removed; a failed sample is left as it was."""

    KEPT = ["1_cleanReads/merlin_hq_1.fastq", "1_cleanReads/merlin_hq_2.fastq",
            "1_cleanReads/qualityFiltered_1.fq", "1_cleanReads/qualityFiltered_2.fq",
            "2_spadesAssembly/assemblyStatistics.txt", "2_spadesAssembly/scaffolds.fasta",
            "3_scaffoldsOrientation/finalScaffold.fasta", "3_scaffoldsOrientation/insert_size_histogram.pdf",
            "4_createConsensus/merlin_genome.fasta", "5_refineAssembly/finalScaffold.fasta",
            "5_refineAssembly/notRefined.txt", "6_createConsensus/dedupped.bai", "6_createConsensus/dedupped.bam",
            "6_createConsensus/merlin_genome.fasta", "6_createConsensus/output_filtered.vcf.gz",
            "6_createConsensus/output_filtered.vcf.gz.tbi", "merlin.conf", "tools.log"]
    LOG = "Date: x\nIntermediate files removed: 156 files, 546 MB (Leave intermediate files: No)\n"

    def setUp(self):
        import tempfile, shutil
        self.h = _load_harness()
        self.run_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.run_dir))

    def make(self, sample, names, log=LOG):
        for name in names:
            path = self.run_dir / sample / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x")
        (self.run_dir / sample / "logFile.log").write_text(log)

    def test_exactly_the_keep_list_passes(self):
        self.make("merlin", self.KEPT)
        self.assertEqual(self.h.check_intermediates(self.run_dir), [])

    def test_an_intermediate_file_left_behind_fails(self):
        self.make("merlin", self.KEPT + ["6_createConsensus/pileup.txt", "3_scaffoldsOrientation/ragout-out/a.fa"])
        problems = self.h.check_intermediates(self.run_dir)
        self.assertTrue(any("6_createConsensus/pileup.txt" in p for p in problems), problems)
        self.assertTrue(any("ragout-out/a.fa" in p for p in problems), problems)

    def test_a_kept_file_removed_fails(self):
        self.make("merlin", [n for n in self.KEPT if n != "6_createConsensus/dedupped.bam"])
        self.assertTrue(any("6_createConsensus/dedupped.bam" in p for p in self.h.check_intermediates(self.run_dir)))

    def test_no_log_line_fails(self):
        self.make("merlin", self.KEPT, log="Date: x\n")
        self.assertTrue(any("Intermediate files removed" in p for p in self.h.check_intermediates(self.run_dir)))

    def test_a_failed_sample_is_not_cleaned(self):
        self.make("merlin", self.KEPT)
        self.make("badsample", ["FAILED", "badsample.conf", "tools.log"], log="Date: x\nERROR in stage input check\n")
        self.assertEqual(self.h.check_intermediates(self.run_dir, failed="badsample"), [])
        self.make("badsample", ["FAILED"], log="Intermediate files removed: 1 file, 0.0 MB (Leave intermediate files: No)\n")
        self.assertTrue(any("badsample" in p for p in self.h.check_intermediates(self.run_dir, failed="badsample")))


class OnlyTheCoverageGapRunKeepsIntermediateFiles(unittest.TestCase):
    """Its checks read stage 5's joined pieces, which the keep-list removes (#129)."""

    def keep_setting(self, **mode):
        import json, subprocess, sys, tempfile, shutil
        run_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, run_dir)
        code = DRIVE_HEADLESS.replace("h.run_pipeline(Path(%(run_dir)r))",
                                      "h.run_pipeline(Path(%(run_dir)r), **" + repr(mode) + ")")
        code = code % {"utils": str(REPO / "src" / "scripts" / "utils"), "harness": str(HARNESS),
                       "run_dir": run_dir}
        out = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout.strip().splitlines()[-1])["settings"][2]

    def test_coverage_gap_keeps_them(self):
        self.assertIs(self.keep_setting(coverage_gap=True), True)

    def test_the_other_modes_remove_them(self):
        for mode in ({}, {"variant_reads": True}, {"missing_end": True}, {"with_failing_sample": True}):
            with self.subTest(mode=mode):
                self.assertIs(self.keep_setting(**mode), False)



# The stage time lines of a plain smoke run's logFile.log on master before #128 (2026-12-06).
MASTER_TIMES = """Quality filtering: yesQuality filtering started at 18:49
Quality filtering ended at 18:49
De novo assembly started at 18:49
De novo assembly ended at 18:51
Scaffolding started at 18:51
Scaffolding finishes at 18:52First consensus calling started at 18:52
First consensus calling ended at 18:53
Assembly sequence refining started at 18:53
Assembly sequence refining ended at 18:53Second consensus calling started at 18:53
Second consensus calling ended at 18:56
"""
FIXED_TIMES = """Quality filtering: yes
Quality filtering started at 18:49

\n[prinseq] ...
Quality filtering ended at 18:49

De novo assembly started at 18:49
De novo assembly ended at 18:51

Scaffolding started at 18:51
Scaffolding ended at 18:52
First consensus calling started at 18:52

First consensus calling ended at 18:53

Assembly sequence refining started at 18:53

Assembly sequence refining ended at 18:53
Second consensus calling started at 18:53

Second consensus calling ended at 18:56

"""


class StageTimeLines(unittest.TestCase):
    """#128: every stage's started at / ended at line ends straight after its time, and each of the
    six stages (all on in every smoke run) has both."""

    def setUp(self):
        self.h = _load_harness()

    def test_the_fixed_log_passes(self):
        self.assertEqual(self.h.check_stage_times(FIXED_TIMES), [])

    def test_master_before_128_fails(self):
        problems = self.h.check_stage_times(MASTER_TIMES)
        joined = "\n".join(problems)
        self.assertIn("Quality filtering: yesQuality filtering started at 18:49", joined)
        self.assertIn("Scaffolding finishes at 18:52First consensus calling started at 18:52", joined)
        self.assertIn("Assembly sequence refining ended at 18:53Second consensus", joined)
        self.assertIn("Scaffolding ended at", joined)   # missing: master says "finishes"

    def test_a_stage_without_its_pair(self):
        text = FIXED_TIMES.replace("First consensus calling ended at 18:53\n", "")
        self.assertEqual(self.h.check_stage_times(text),
                         ["logFile.log has no 'First consensus calling ended at HH:MM' line"])


class ThroughTheWindow(unittest.TestCase):
    """#126 --via-window: the batch runs through the real window, offscreen, on its worker thread."""

    def setUp(self):
        self.h = _load_harness()

    def window(self, **over):
        seen = {"dialog": ["Warning", "Assembly finished", "1 of 2 samples completed.\n..."],
                "ticks": 900, "max_gap": 0.2}
        seen.update(over)
        return seen

    def test_a_good_run_passes(self):
        self.assertEqual(self.h.check_window(self.window()), [])

    def test_no_dialog(self):
        self.assertIn("no end-of-batch dialog", self.h.check_window(self.window(dialog=None))[0])

    def test_the_wrong_dialog(self):
        for dialog in (["Information", "Assembly finished", "1 of 2 samples completed."],
                       ["Critical", "Assembly stopped", "Assembly stopped unexpectedly."],
                       ["Warning", "Assembly finished", "0 of 2 samples completed."]):
            with self.subTest(dialog=dialog):
                self.assertTrue(self.h.check_window(self.window(dialog=dialog)))

    def test_a_frozen_window(self):
        problems = self.h.check_window(self.window(max_gap=7.5))
        self.assertEqual(len(problems), 1)
        self.assertIn("7.5 s", problems[0])

    @unittest.skipUnless(importlib.util.find_spec("PyQt5"), "needs PyQt5 (the app env, src/condaApp)")
    def test_the_window_gets_the_smoke_settings_and_reports_its_dialog(self):
        import json, os, subprocess, sys, tempfile, shutil
        run_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, run_dir)
        window = {}
        code = DRIVE_HEADLESS.replace("h.run_pipeline(Path(%(run_dir)r))",
                                      "h.run_pipeline(Path(%(run_dir)r), window=window)")
        code = code.replace("seen = {}", "seen = {}; window = {}").replace(
            "print(json.dumps(seen))",
            "seen['window'] = window; seen['cwd_kept'] = os.getcwd() == here; print(json.dumps(seen))")
        code = code.replace("import json, sys", "import json, os, sys\nhere = os.getcwd()")
        code = code % {"utils": str(REPO / "src" / "scripts" / "utils"), "harness": str(HARNESS),
                       "run_dir": run_dir}
        out = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             universal_newlines=True, env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
        self.assertEqual(out.returncode, 0, out.stderr)
        seen = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertEqual(seen["settings"], [4, 8, False, str(REPO) + "/", run_dir])
        self.assertEqual(seen["seq"], "ACGT")
        self.assertEqual(seen["window"]["dialog"][:2], ["Information", "Assembly finished"])
        self.assertIn("1 of 1 samples completed", seen["window"]["dialog"][2])
        self.assertIn("PyQt5", " ".join(seen["qt"]))
        # The window moves into the batch folder when it finishes; the harness's own relative paths
        # (--golden) must still work afterwards.
        self.assertTrue(seen["cwd_kept"])


if __name__ == "__main__":
    unittest.main()
