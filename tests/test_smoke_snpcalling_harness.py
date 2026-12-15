"""Fast tests for the SNP-calling smoke harness's pure parts (tests/harness/smoke_snpcalling.py), #68.

The heavy run (the real SNP-calling module) is manual; these check the VCF reading and the sanity
checks against the truth set. Thresholds were fixed before the first real run was looked at:
  merlin    (reads from the reference itself): at most 5 passing SNVs
  merlinVar (Merlin + ~3,900 SNPs): >= 95% of the truth set recovered, <= 5% of calls outside it
"""

import shutil
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HARNESS = REPO / "tests" / "harness" / "smoke_snpcalling.py"


def load():
    import importlib.util
    spec = importlib.util.spec_from_file_location("smoke_snpcalling", str(HARNESS))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HEADER = "##fileformat=VCFv4.0\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"


def vcf(records):
    return HEADER + "".join("merlinGenome\t%d\t.\t%s\t%s\t60\t%s\tDP=50\n" % r for r in records)


class Threads(unittest.TestCase):
    """#198: lofreq's bar runs SNP calling at --pp-threads 1 as well as 4 (the golden's)."""

    def test_four_by_default_and_any_count_on_request(self):
        m = load()
        self.assertEqual(m.settings()["numThreadsCombo"], "4")
        self.assertEqual(m.settings(threads=1)["numThreadsCombo"], "1")

    def test_a_count_other_than_four_cannot_be_compared_with_the_golden(self):
        import contextlib, io
        m = load()
        err = io.StringIO()
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(err):
            m.main(["--threads", "1", "--golden", "x.manifest"])
        self.assertIn("the golden was recorded at 4 threads", err.getvalue())


class ReadVcf(unittest.TestCase):

    def test_reads_passing_records_only(self):
        h = load()
        d = Path(tempfile.mkdtemp(prefix="snp_vcf_"))
        self.addCleanup(shutil.rmtree, str(d))
        (d / "s.vcf").write_text(vcf([(10, "A", "G", "PASS"), (20, "C", "T", "min_snvqual_48"), (30, "G", "A", ".")]))
        self.assertEqual(h.passing_snvs(d / "s.vcf"), {(10, "A", "G"), (30, "G", "A")})


class Sanity(unittest.TestCase):

    def setUp(self):
        self.h = load()
        self.truth = {(p, "A", "G") for p in range(1, 1001)}

    def test_merlin_sample_must_be_nearly_clean(self):
        self.assertEqual(self.h.check_reference_sample({(i, "A", "G") for i in range(5)}), [])
        self.assertTrue(self.h.check_reference_sample({(i, "A", "G") for i in range(6)}))

    def test_merlinvar_recall_and_precision(self):
        good = set(list(self.truth)[:960]) | {(5000 + i, "C", "T") for i in range(40)}   # 96% recall, 4% extra
        self.assertEqual(self.h.check_variant_sample(good, self.truth), [])
        low_recall = set(list(self.truth)[:900])
        self.assertTrue(any("recovered" in p for p in self.h.check_variant_sample(low_recall, self.truth)))
        noisy = set(self.truth) | {(5000 + i, "C", "T") for i in range(80)}               # ~7.4% extra
        self.assertTrue(any("outside" in p for p in self.h.check_variant_sample(noisy, self.truth)))

    def test_wrong_alt_base_does_not_count(self):
        wrong = {(p, "A", "T") for p, _, _ in self.truth}
        self.assertTrue(self.h.check_variant_sample(wrong, self.truth))

    def test_truth_fixture_loads(self):
        truth = self.h.load_truth()
        self.assertEqual(len(truth), 3893)
        self.assertIn((1334, "C", "A"), truth)


class Fingerprint(unittest.TestCase):

    def vcf_with(self, run, date, tmp, q="30", when="Wed Dec  9 21:41:56 2026"):
        # lofreq 2.1.5's wrapper merges regions with bcftools concat, which stamps its command line with
        # the time it ran (#198, #199)
        return ("##fileformat=VCFv4.0\n##fileDate=%s\n##source=lofreq call -q %s -Q 30 -f %s/inputs/ref.fasta "
                "-o /tmp/lofreq2_call_parallel%s/0.vcf.gz s.bam\n##reference=%s/inputs/ref.fasta\n"
                "##bcftools_concatVersion=1.24+htslib-1.24\n"
                "##bcftools_concatCommand=concat -a -O z -o /tmp/lofreq2_call_parallel%s/concat.vcf.gz "
                "/tmp/lofreq2_call_parallel%s/0.vcf.gz; Date=%s\n"
                "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\ng\t10\t.\tA\tG\t60\tPASS\tDP=5\n"
                % (date, q, run, tmp, run, tmp, tmp, when))

    def test_date_run_folder_and_lofreq_temp_name_are_ignored_but_arguments_are_not(self):
        h = load()
        a = Path(tempfile.mkdtemp(prefix="snpfp_a_"))
        b = Path(tempfile.mkdtemp(prefix="snpfp_b_"))
        self.addCleanup(shutil.rmtree, str(a))
        self.addCleanup(shutil.rmtree, str(b))
        (a / "output").mkdir()
        (b / "output").mkdir()
        (a / "output" / "s_SNPs.vcf").write_text(self.vcf_with(a, "20261205", "6pujn_sa"))
        (b / "output" / "s_SNPs.vcf").write_text(self.vcf_with(b, "20261206", "e3f78t4i", when="Thu Dec 10 08:02:13 2026"))
        self.assertEqual(h.fingerprints(a / "output"), h.fingerprints(b / "output"))
        (b / "output" / "s_SNPs.vcf").write_text(self.vcf_with(b, "20261206", "e3f78t4i", q="20"))
        self.assertNotEqual(h.fingerprints(a / "output"), h.fingerprints(b / "output"))


class TheNamesBefore341(unittest.TestCase):
    """#341: the tools see plain names in the sample's temp folder, and the BAM's @PG lines and lofreq's
    ##source name them. The goldens hold the names before, after the sample: fingerprints put those back."""

    def setUp(self):
        self.h = load()
        self.d = Path(tempfile.mkdtemp(prefix="snp_names_"))
        self.addCleanup(shutil.rmtree, str(self.d))

    def fingerprint(self, sample, text):
        (self.d / (sample + "_SNPs.vcf_snpFreq.txt")).write_text(text)
        return self.h.fingerprints(self.d)[sample + "_SNPs.vcf_snpFreq.txt"]

    def test_each_samples_plain_names_count_as_its_old_ones(self):
        for sample in ("merlin", "merlinVar"):
            with self.subTest(sample=sample):
                old = "-x %s_4864985345_tempFolder/reference -1 %s_4864985345_tempFolder/%s_polytails_1.fastq\n" % (
                    sample, sample, sample)
                new = "-x sample_tempFolder/reference -1 sample_tempFolder/sample_polytails_1.fastq\n"
                self.assertEqual(self.fingerprint(sample, new), self.fingerprint(sample, old))

    def test_but_not_as_another_samples(self):
        new = "sample_tempFolder/sample_markedDuplicates.bam\n"
        self.assertNotEqual(self.fingerprint("merlin", new),
                            self.fingerprint("merlin", "merlinVar_4864985345_tempFolder/merlinVar_markedDuplicates.bam\n"))


class TheStartFolder(unittest.TestCase):
    """#341, --via-window: nothing may be left in the folder the window was started from."""

    def test_empty_or_not(self):
        h = load()
        run = Path(tempfile.mkdtemp(prefix="snp_start_"))
        self.addCleanup(shutil.rmtree, str(run))
        (run / "work").mkdir()
        self.assertEqual(h.check_start_folder_empty(run), [])
        (run / "work" / "broken_4864985345_tempFolder").mkdir()
        self.assertEqual(h.check_start_folder_empty(run),
                         ["left in the folder the window was started from (#341): broken_4864985345_tempFolder"])


class RunnerFilesAndFailover(unittest.TestCase):
    """#48: the command runner adds <sample>_logFile.txt, <sample>_tools.log and batch_summary.txt,
    none fingerprinted (the golden predates them); --with-failing-sample puts a sample trim_galore
    rejects first, which must fail alone, with a FAILED marker and no outputs."""

    def setUp(self):
        self.h = load()
        self.d = Path(tempfile.mkdtemp(prefix="snp_runner_"))
        self.addCleanup(shutil.rmtree, str(self.d))

    def test_runner_files_and_the_failed_sample_are_not_fingerprinted(self):
        (self.d / "merlin_SNPs.vcf_snpFreq.txt").write_text("x\n")
        before = self.h.fingerprints(self.d)
        (self.d / "merlin_logFile.txt").write_text("\n12:00:01 OK lofreq (9.0 s)\n")
        (self.d / "merlin_tools.log").write_text("=== 12:00:01 lofreq exit 0\n")
        (self.d / "batch_summary.txt").write_text("1 of 2 samples completed.\n")
        (self.d / "broken_FAILED").write_text("stage: quality filtering\n")
        self.assertEqual(self.h.fingerprints(self.d, skip=[self.h.BROKEN]), before)

    def test_broken_sample_has_exactly_one_short_quality_line_per_mate(self):
        pair = self.h.write_broken_sample(self.d)
        self.assertEqual([p.name for p in pair], ["broken_1.fastq", "broken_2.fastq"])
        for p in pair:
            lines = p.read_text().splitlines()
            short = [i for i in range(0, len(lines), 4) if len(lines[i + 3]) != len(lines[i + 1])]
            self.assertEqual(len(short), 1)

    def write(self, ok, failed):
        for s in ok:
            (self.d / (s + "_SNPs.vcf")).write_text("##fileformat=VCFv4.0\n")
        for s in failed:
            (self.d / (s + "_FAILED")).write_text(
                "GRACy: this sample FAILED (now)\nstage: input check\nerror: FastqError: broken_1.fastq: "
                "record 501 has a quality line of length 140 but a sequence of length 150\n")
        (self.d / "batch_summary.txt").write_text("%d of %d samples completed.\n" % (len(ok), len(ok) + len(failed)))

    def test_batch_outcome(self):
        good = list(self.h.SAMPLES)
        self.write(good, [self.h.BROKEN])
        self.assertEqual(self.h.check_batch(self.d, good, [self.h.BROKEN]), [])
        self.assertTrue(self.h.check_batch(self.d, good, []))
        (self.d / (self.h.BROKEN + "_SNPs.vcf")).write_text("partial\n")
        self.assertTrue(any("output" in p for p in self.h.check_batch(self.d, good, [self.h.BROKEN])))

    def test_the_input_check_must_catch_the_broken_sample(self):
        """#86: before, trim_galore rejected it at quality filtering."""
        good = list(self.h.SAMPLES)
        self.write(good, [self.h.BROKEN])
        (self.d / (self.h.BROKEN + "_FAILED")).write_text(
            "GRACy: this sample FAILED (now)\nstage: quality filtering\ntool: trim_galore\n")
        self.assertTrue(any("input check" in p for p in self.h.check_batch(self.d, good, [self.h.BROKEN])))



class Deliverables(unittest.TestCase):
    """#82 / #73: every sample delivers the BAM lofreq called from (named _alignment_sorted.bam) with its
    index, and its SNP table as <sample>_snpTable.txt; the smoke test runs both Deduplication settings."""

    def setUp(self):
        self.h = load()
        self.d = Path(tempfile.mkdtemp(prefix="snp_out_"))
        self.addCleanup(shutil.rmtree, str(self.d))

    def test_expected_outputs_include_the_table_and_the_bam_index(self):
        want = {s + x for s in ("merlin", "merlinVar") for x in (
            "_SNPs.vcf", "_SNPs.vcf_snpEffect.txt", "_SNPs.vcf_snpFreq.txt", "_alignment_sorted.bam",
            "_alignment_sorted.bam.bai", "_snpTable.txt", "_logFile.txt", "_tools.log")} | {"batch_summary.txt"}
        self.assertEqual(self.h.expected_outputs(("merlin", "merlinVar"), []), want)
        failed = self.h.expected_outputs(("merlin",), ["broken"])
        self.assertTrue({"broken_FAILED", "broken_logFile.txt", "broken_tools.log"} <= failed)
        self.assertFalse(any(f.startswith("broken_") and "alignment" in f for f in failed))

    def test_both_deduplication_settings(self):
        self.assertEqual(self.h.settings(True)["deduplicationCombo"], "Yes")
        self.assertEqual(self.h.settings(False)["deduplicationCombo"], "No")
        self.assertEqual(self.h.settings(False)["numThreadsCombo"], "4")

    BOWTIE = "@HD\tVN:1.0\tSO:coordinate\n@SQ\tSN:merlinGenome\tLN:235646\n@PG\tID:bowtie2\tPN:bowtie2\n"
    MARKED = "@RG\tID:id\tSM:Consensus\n@PG\tID:MarkDuplicates\tPN:MarkDuplicates\n"

    def test_bam_is_the_one_lofreq_used(self):
        self.assertEqual(self.h.check_bam_header(self.BOWTIE + self.MARKED, dedup=True), [])
        self.assertTrue(self.h.check_bam_header(self.BOWTIE, dedup=True))          # pre-marking BAM (#82)
        self.assertEqual(self.h.check_bam_header(self.BOWTIE, dedup=False), [])
        self.assertTrue(self.h.check_bam_header(self.BOWTIE + self.MARKED, dedup=False))

    EFFECT = ("Position\tStrand\tRelativePosition\tFrequency\tCoverage\tRefBase\tTargetBase\tRefCodon\t"
              "TargetCodon\tRefAA\tTargetAA\n"
              "RL1\t1444\t+\t78\t100.0\t39.0\tC\tT\tCAC\tCAT\tH\tH\n"
              "RL1\t1585\t+\t219\t100.0\t58.0\tA\tC\tCTA\tCTC\tL\tL\n")

    def table(self, rows):
        return ("Gene\tPosGenome\tPosGene\tRefCodon\tAltCodon\tRefAA\tAltAA\tmerlinVar\t\n"
                + "".join("RL1\t%d\t78\tCAC\tCAT\tH\tH\t100.0\t\n" % p for p in rows))

    def test_snp_table_has_one_row_per_coding_snp(self):
        (self.d / "e.txt").write_text(self.EFFECT)
        (self.d / "t.txt").write_text(self.table([1444, 1585]))
        self.assertEqual(self.h.check_snp_table(self.d / "t.txt", self.d / "e.txt", "merlinVar"), [])
        self.assertTrue(self.h.check_snp_table(self.d / "t.txt", self.d / "e.txt", "merlin"))      # wrong sample
        (self.d / "t.txt").write_text(self.table([1444]))
        self.assertTrue(self.h.check_snp_table(self.d / "t.txt", self.d / "e.txt", "merlinVar"))
        self.assertTrue(self.h.check_snp_table(self.d / "missing.txt", self.d / "e.txt", "merlinVar"))


DRIVE_HEADLESS = r"""
import json, sys
sys.path.insert(0, %(utils)r)
import importlib.util
from pathlib import Path
spec = importlib.util.spec_from_file_location("smoke_snpcalling", %(harness)r)
h = importlib.util.module_from_spec(spec); spec.loader.exec_module(h)
import snpcallingpipeline
seen = {}
def fake(pairs, settings, log=print, on_sample=None):
    seen["pairs"] = [[Path(a).name, Path(b).name] for a, b in pairs]
    seen["settings"] = {k: getattr(settings, k) for k in settings.__dataclass_fields__}
    return []
snpcallingpipeline.call_snps_batch = fake
h.write_broken_sample = lambda folder: (Path(folder).mkdir(parents=True, exist_ok=True), [Path(folder) / "broken_1.fastq", Path(folder) / "broken_2.fastq"])[1]
seen["out"] = str(h.run_once(Path(%(run_dir)r), failing=%(failing)r, dedup=%(dedup)r))
seen["qt"] = sorted(m for m in sys.modules if m.startswith("PyQt"))
print(json.dumps(seen))
"""


class DrivesThePipelineHeadless(unittest.TestCase):
    """#135: the harness calls call_snps_batch itself, with no window and no Qt."""

    def drive(self, failing=False, dedup=True):
        import json, subprocess, sys
        run_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, run_dir)
        code = DRIVE_HEADLESS % {"utils": str(REPO / "src" / "scripts" / "utils"), "harness": str(HARNESS),
                                 "run_dir": run_dir, "failing": failing, "dedup": dedup}
        out = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return run_dir, json.loads(out.stdout.strip().splitlines()[-1])

    def test_the_settings_the_window_would_build(self):
        run_dir, seen = self.drive()
        inputs = run_dir + "/inputs/"
        self.assertEqual(seen["pairs"], [["merlin_1.fastq", "merlin_2.fastq"], ["merlinVar_1.fastq", "merlinVar_2.fastq"]])
        self.assertEqual(seen["settings"], {
            "threads": 4, "base_quality": 30, "deduplication": True,
            "reference_fasta": inputs + "merlin_reference.fasta",
            "annotation_gff": inputs + "merlin_reference.fasta_annotation.gff",
            "cds_fasta": inputs + "merlin_reference.fasta_cds.fasta", "batch_dir": run_dir + "/output",
            "installation_directory": str(REPO) + "/", "scratch_dir": run_dir + "/work"})
        self.assertEqual(seen["out"], run_dir + "/output")
        self.assertEqual(seen["qt"], [])

    def test_no_dedup(self):
        _, seen = self.drive(dedup=False)
        self.assertIs(seen["settings"]["deduplication"], False)

    def test_the_failing_sample_runs_first(self):
        _, seen = self.drive(failing=True)
        self.assertEqual(seen["pairs"][0], ["broken_1.fastq", "broken_2.fastq"])
        self.assertEqual(len(seen["pairs"]), 3)


class ThroughTheWindow(unittest.TestCase):
    """#140 --via-window: the batch runs through the real window, offscreen, on its worker thread."""

    def setUp(self):
        self.h = load()

    def window(self, **over):
        seen = {"dialog": ["Warning", "SNP calling finished", "2 of 3 samples completed.\n..."],
                "ticks": 900, "max_gap": 0.2}
        seen.update(over)
        return seen

    def test_a_good_run_passes(self):
        self.assertEqual(self.h.check_window(self.window()), [])

    def test_no_dialog(self):
        self.assertIn("no end-of-batch dialog", self.h.check_window(self.window(dialog=None))[0])

    def test_the_wrong_dialog(self):
        for dialog in (["Information", "SNP calling finished", "2 of 3 samples completed."],
                       ["Critical", "SNP calling stopped", "SNP calling stopped unexpectedly."],
                       ["Warning", "SNP calling finished", "1 of 3 samples completed."]):
            with self.subTest(dialog=dialog):
                self.assertTrue(self.h.check_window(self.window(dialog=dialog)))

    def test_a_frozen_window(self):
        problems = self.h.check_window(self.window(max_gap=7.5))
        self.assertEqual(len(problems), 1)
        self.assertIn("7.5 s", problems[0])

    def test_it_needs_the_failing_sample_and_deduplication(self):
        import contextlib, io
        # (argparse's usage line names every option, so check the harness's own messages)
        for argv, needs in ((["--via-window"], "--via-window checks the --with-failing-sample batch"),
                            (["--via-window", "--with-failing-sample", "--no-dedup"],
                             "--via-window runs with deduplication on")):
            with self.subTest(argv=argv):
                err = io.StringIO()
                with contextlib.redirect_stderr(err), self.assertRaises(SystemExit):
                    self.h.main(argv)
                self.assertIn(needs, err.getvalue())

    def test_the_window_gets_the_smoke_settings_and_reports_its_dialog(self):
        import importlib.util, json, os, subprocess, sys
        if not importlib.util.find_spec("PyQt5"):
            self.skipTest("needs PyQt5 (the app env, src/condaApp)")
        run_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, run_dir)
        code = (DRIVE_HEADLESS
                .replace("import json, sys", "import json, os, sys\nhere = os.getcwd()")
                .replace("seen = {}", "seen = {}; window = {}")
                .replace("dedup=%(dedup)r)", "dedup=%(dedup)r, window=window)")
                .replace("print(json.dumps(seen))",
                         "seen['window'] = window; seen['cwd_kept'] = os.getcwd() == here; print(json.dumps(seen))"))
        code = code % {"utils": str(REPO / "src" / "scripts" / "utils"), "harness": str(HARNESS),
                       "run_dir": run_dir, "failing": True, "dedup": True}
        out = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             universal_newlines=True, env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
        self.assertEqual(out.returncode, 0, out.stderr)
        seen = json.loads(out.stdout.strip().splitlines()[-1])
        # The same settings as the headless run, chosen in the window's widgets; its scratch folder is
        # its own, inside the output folder (#341), not the work folder it was started from.
        inputs = run_dir + "/inputs/"
        scratch = seen["settings"].pop("scratch_dir")
        self.assertEqual(os.path.dirname(scratch), run_dir + "/output")
        self.assertTrue(os.path.basename(scratch).startswith(".scratch_snpcalling_"))
        self.assertEqual(seen["settings"], {
            "threads": 4, "base_quality": 30, "deduplication": True,
            "reference_fasta": inputs + "merlin_reference.fasta",
            "annotation_gff": inputs + "merlin_reference.fasta_annotation.gff",
            "cds_fasta": inputs + "merlin_reference.fasta_cds.fasta", "batch_dir": run_dir + "/output",
            "installation_directory": str(REPO) + "/"})
        self.assertEqual(seen["pairs"][0], ["broken_1.fastq", "broken_2.fastq"])
        self.assertEqual(len(seen["pairs"]), 3)
        self.assertEqual(seen["out"], run_dir + "/output")
        self.assertEqual(seen["window"]["dialog"][:2], ["Information", "SNP calling finished"])
        self.assertIn("PyQt5", " ".join(seen["qt"]))
        self.assertTrue(seen["cwd_kept"])


class EveryEffectIsWorkedOutAgain(unittest.TestCase):
    """#330: the harness's own effects, apart from the pipeline's code."""

    GENOME = "CC" + "ATGGAATAA" + "T" + "TTAGC" + "GTAC" + "CAT" + "C"   # P 3-11; M, read ATG GCT AA: 13-17, 22-24

    def setUp(self):
        self.h = load()
        self.out = Path(tempfile.mkdtemp(prefix="snp_eff_"))
        self.addCleanup(shutil.rmtree, str(self.out))
        (self.out / "a.gff").write_text("".join(
            "g\tGRACy\t%s\t%d\t%d\t.\t%s\t.\tID=%s;Name=%s;\n" % (kind, a, b, strand, name, name)
            for kind, a, b, strand, name in (("gene", 3, 11, "+", "P"), ("CDS", 3, 11, "+", "P"), ("gene", 13, 24, "-", "M"),
                                             ("CDS", 13, 17, "-", "M"), ("CDS", 22, 24, "-", "M"))))
        (self.out / "s.vcf").write_text(vcf([(6, "G", "C", "PASS"), (16, "G", "T", "PASS"), (24, "T", "A", "PASS"),
                                             (20, "A", "C", "PASS")]))

    ROWS = [["P", "6", "+", "4", "99", "20", "G", "C", "GAA", "CAA", "E", "Q"],
            ["M", "16", "-", "5", "99", "20", "C", "A", "GCT", "GAT", "A", "D"],
            ["M", "24", "-", "1", "99", "20", "A", "T", "ATG", "TTG", "M", "L"]]

    def problems(self, rows, header=None):
        (self.out / "e.txt").write_text("".join("\t".join(r) + "\n" for r in [header or self.h.EFFECT_HEADER] + rows))
        return self.h.check_effects(self.out / "e.txt", self.out / "s.vcf", self.GENOME, self.out / "a.gff")

    def test_accepts_the_right_effects(self):
        self.assertEqual(self.problems(self.ROWS), [])

    def test_flags_a_wrong_a_missing_and_an_extra_effect(self):
        wrong = [self.ROWS[0], self.ROWS[1][:3] + ["4"] + self.ROWS[1][4:], self.ROWS[2]]
        self.assertEqual(len(self.problems(wrong)), 2)                       # one missing, one not expected
        self.assertIn("missing", self.problems(self.ROWS[:2])[0])            # the gene's first base
        self.assertIn("not expected", self.problems(self.ROWS + [["P", "20"] + self.ROWS[0][2:]])[0])

    def test_flags_the_old_column_names(self):
        self.assertIn("header", self.problems(self.ROWS, self.h.EFFECT_HEADER[1:])[0])


if __name__ == "__main__":
    unittest.main()
