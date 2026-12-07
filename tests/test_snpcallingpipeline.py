"""The headless SNP calling pipeline (src/scripts/utils/snpcallingpipeline.py), #135 / ADR-0007.

These run without Qt or the toolchain, so they run in CI. A sample whose reads fail the input check
(#86) fails before any tool runs; one whose reads pass fails at its first tool (the reference index,
on a reference that doesn't exist): enough to drive the batch end to end.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UTILS = os.path.join(REPO, "src", "scripts", "utils")
sys.path.insert(0, UTILS)

import batch  # noqa: E402
import snpcallingpipeline as scp  # noqa: E402

GOOD_1 = "@r1/1\nACGT\n+\nIIII\n"
GOOD_2 = "@r1/2\nACGT\n+\nIIII\n"
CUT_1 = "@r1/1\nACGT\n"   # cut off after the sequence line: fails the input check


class Batch(unittest.TestCase):
    """A batch folder, a scratch folder and a caller's folder, each empty to start with."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.reads = os.path.join(self.dir, "reads")
        self.batch_dir = os.path.join(self.dir, "out")
        self.scratch = os.path.join(self.dir, "scratch")
        self.caller = os.path.join(self.dir, "caller")
        for d in (self.reads, self.scratch, self.caller):
            os.mkdir(d)
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.caller)
        self.addCleanup(os.environ.__setitem__, "PATH", os.environ.get("PATH", ""))
        self.lines = []

    def pair(self, name, read1=CUT_1, read2=GOOD_2):
        paths = []
        for n, text in ((1, read1), (2, read2)):
            paths.append(os.path.join(self.reads, "%s_%d.fastq" % (name, n)))
            with open(paths[-1], "w") as fh:
                fh.write(text)
        return tuple(paths)

    def settings(self, **overrides):
        values = dict(threads=4, base_quality=30, deduplication=True,
                      reference_fasta=os.path.join(self.dir, "missing_reference.fasta"),
                      annotation_gff=os.path.join(self.dir, "ann.gff"), cds_fasta=os.path.join(self.dir, "cds.fasta"),
                      batch_dir=self.batch_dir, installation_directory=REPO + "/", scratch_dir=self.scratch)
        values.update(overrides)
        return scp.RunSettings(**values)

    def run_batch(self, pairs, on_sample=None, **overrides):
        return scp.call_snps_batch(list(pairs), self.settings(**overrides), log=self.lines.append,
                                   on_sample=on_sample)

    def out(self, name):
        return os.path.join(self.batch_dir, name)


class NoWindowNeeded(unittest.TestCase):

    def test_importing_the_pipeline_loads_no_qt(self):
        # A fresh interpreter: this test process may have loaded Qt for other tests.
        code = ("import sys; sys.path.insert(0, %r); import snpcallingpipeline; "
                "print(sorted(m for m in sys.modules if m.split('.')[0] in ('PyQt5', 'numpy', 'matplotlib')))"
                % UTILS)
        out = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "[]")


class ABatch(Batch):

    def test_a_failed_sample_and_the_batch_carries_on(self):
        results = self.run_batch([self.pair("broken"), self.pair("other")])
        self.assertEqual([(r.name, r.ok, r.stage) for r in results],
                         [("broken", False, "input check"), ("other", False, "input check")])
        self.assertTrue(os.path.isfile(self.out("broken_FAILED")))
        self.assertTrue(os.path.isfile(self.out("other_FAILED")))
        with open(self.out(batch.SUMMARY_NAME)) as fh:
            self.assertIn("0 of 2 samples completed", fh.read())
        self.assertTrue(any("Sample broken FAILED in stage input check" in l for l in self.lines))

    def test_the_pairs_run_in_selection_order(self):
        results = self.run_batch([self.pair("zeta"), self.pair("alpha"), self.pair("mid")])
        self.assertEqual([r.name for r in results], ["zeta", "alpha", "mid"])

    def test_each_sample_is_announced_first(self):
        seen = []

        def on_sample(pair):   # before anything else in the sample: no log file yet
            name = os.path.basename(pair[0])[:-len("_1.fastq")]
            seen.append((pair, os.path.exists(self.out(name + "_logFile.txt"))))
        b, a = self.pair("b"), self.pair("a")
        self.run_batch([b, a], on_sample=on_sample)
        self.assertEqual(seen, [(b, False), (a, False)])

    def test_it_works_in_the_scratch_folder_and_gives_the_callers_folder_back(self):
        # Reads that pass the check: the sample makes its temp folder, then fails at the reference index.
        results = self.run_batch([self.pair("a", read1=GOOD_1)])
        self.assertEqual((results[0].ok, results[0].stage), (False, "reference index"))
        self.assertEqual(os.getcwd(), self.caller)
        self.assertEqual(os.listdir(self.caller), [])
        self.assertEqual(os.listdir(self.scratch), ["a_4864985345_tempFolder"])

    def test_the_callers_folder_is_given_back_when_the_batch_raises(self):
        def boom(pair):   # Ctrl-C still stops the run: the batch catches only Exception
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.run_batch([self.pair("a")], on_sample=boom)
        self.assertEqual(os.getcwd(), self.caller)

    def test_call_snps_sample_raises_what_failed_it(self):
        from fastqcheck import FastqError
        with self.assertRaises(FastqError):
            scp.call_snps_sample(self.pair("a"), self.settings(), log=self.lines.append)
        self.assertEqual(os.getcwd(), self.caller)
        self.assertTrue(os.path.isfile(self.out("a_logFile.txt")))


class TheInputsAreCheckedFirst(Batch):
    """Today's five checks before a run (#135 decision 3), in today's order, with today's texts."""

    OUTPUT = ("An output folder should be selected.",
              "You should open the folder where all the produced output files will be saved")
    FILES = ("No fastq files has been selected.", "You should select at least one paired end reads dataset.\n ")
    REFERENCE = ("A reference genome should be provided",
                 "You should open the fasta formatted sequence file of the genome you are working on")
    ANNOTATION = ("An annotation file should be provided",
                  "You should open the gff formatted annotation file of the genome you are working on")
    CDS = ("A CDS file should be provided",
           "You should open the fasta formatted coding sequence file of the genome you are working on")

    def problems(self, pairs=None, **overrides):
        pairs = [self.pair("a")] if pairs is None else pairs
        return [(p.text, p.detail) for p in scp.check_inputs(pairs, self.settings(**overrides))]

    def test_good_inputs(self):
        self.assertEqual(self.problems(), [])

    def test_a_blank_output_folder_is_no_folder(self):
        # #150: the entry's placeholder isn't text, so "" (or spaces) is the only "no folder".
        for blank in ("", "   "):
            with self.subTest(batch_dir=blank):
                self.assertEqual([t for t, _ in self.problems(batch_dir=blank)], ["An output folder should be selected."])
        self.assertEqual(self.problems(batch_dir="results"), [])

    def test_each_check(self):
        for overrides, expected in ((dict(batch_dir=""), self.OUTPUT),
                                    (dict(pairs=[]), self.FILES),
                                    (dict(reference_fasta=""), self.REFERENCE),
                                    (dict(annotation_gff=""), self.ANNOTATION),
                                    (dict(cds_fasta=""), self.CDS)):
            with self.subTest(overrides=overrides):
                self.assertEqual(self.problems(**overrides), [expected])

    def test_all_problems_in_todays_order(self):
        self.assertEqual(self.problems(pairs=[], batch_dir="", reference_fasta="",
                                       annotation_gff="", cds_fasta=""),
                         [self.OUTPUT, self.FILES, self.REFERENCE, self.ANNOTATION, self.CDS])

    def test_call_snps_batch_raises_before_anything_runs_or_is_written(self):
        with self.assertRaises(ValueError) as caught:
            self.run_batch([], cds_fasta="")
        self.assertIn("No fastq files", str(caught.exception))
        self.assertIn("CDS file", str(caught.exception))
        self.assertFalse(os.path.exists(self.batch_dir))
        self.assertEqual(os.listdir(self.scratch), [])
        self.assertEqual(self.lines, [])


class ListFiles(Batch):

    def test_the_matching_paths_sorted_one_per_line(self):
        for name in ("b_SNPs.vcf", "a_SNPs.vcf", "c.txt"):
            open(os.path.join(self.dir, name), "w").close()
        dest = os.path.join(self.dir, "list")
        scp.listFiles(os.path.join(self.dir, "*SNPs.vcf"), dest)
        with open(dest) as fh:
            self.assertEqual(fh.read(), "".join(os.path.join(self.dir, n) + "\n" for n in ("a_SNPs.vcf", "b_SNPs.vcf")))


if __name__ == "__main__":
    unittest.main()
