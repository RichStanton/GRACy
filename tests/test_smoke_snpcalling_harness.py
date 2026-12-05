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


if __name__ == "__main__":
    unittest.main()
