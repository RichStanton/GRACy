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

    def vcf_with(self, run, date, tmp, q="30"):
        return ("##fileformat=VCFv4.0\n##fileDate=%s\n##source=lofreq call -q %s -Q 30 -f %s/inputs/ref.fasta "
                "-o /tmp/lofreq2_call_parallel%s/0.vcf.gz s.bam\n##reference=%s/inputs/ref.fasta\n"
                "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\ng\t10\t.\tA\tG\t60\tPASS\tDP=5\n"
                % (date, q, run, tmp, run))

    def test_date_run_folder_and_lofreq_temp_name_are_ignored_but_arguments_are_not(self):
        h = load()
        a = Path(tempfile.mkdtemp(prefix="snpfp_a_"))
        b = Path(tempfile.mkdtemp(prefix="snpfp_b_"))
        self.addCleanup(shutil.rmtree, str(a))
        self.addCleanup(shutil.rmtree, str(b))
        (a / "output").mkdir()
        (b / "output").mkdir()
        (a / "output" / "s_SNPs.vcf").write_text(self.vcf_with(a, "20261205", "6pujn_sa"))
        (b / "output" / "s_SNPs.vcf").write_text(self.vcf_with(b, "20261206", "e3f78t4i"))
        self.assertEqual(h.fingerprints(a / "output"), h.fingerprints(b / "output"))
        (b / "output" / "s_SNPs.vcf").write_text(self.vcf_with(b, "20261206", "e3f78t4i", q="20"))
        self.assertNotEqual(h.fingerprints(a / "output"), h.fingerprints(b / "output"))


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


if __name__ == "__main__":
    unittest.main()
