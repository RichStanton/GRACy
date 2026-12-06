"""The headless reads filtering pipeline (src/scripts/utils/readsfilteringpipeline.py), #133 / ADR-0007.

These run without Qt, numpy, matplotlib or the toolchain, so they run in CI. With every step switched
off a sample runs no tool (its reads are copied, counted and moved to the batch folder), and a sample
whose reads fail the input check (#86) fails before any tool runs: enough to drive the batch end to end.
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
import readsfilteringpipeline as rfp  # noqa: E402

GOOD_1 = "@r1/1\nACGT\n+\nIIII\n@r2/1\nACGT\n+\nIIII\n"
GOOD_2 = "@r1/2\nACGT\n+\nIIII\n@r2/2\nACGT\n+\nIIII\n"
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

    def pair(self, name, read1=GOOD_1, read2=GOOD_2):
        paths = []
        for n, text in ((1, read1), (2, read2)):
            paths.append(os.path.join(self.reads, "%s_%d.fastq" % (name, n)))
            with open(paths[-1], "w") as fh:
                fh.write(text)
        return tuple(paths)

    def settings(self, **overrides):
        values = dict(threads=4, batch_dir=self.batch_dir, host_removal=False, name_recoding=False,
                      trimming=False, deduplication=False, merlin_alignment=False,
                      installation_directory=REPO + "/", scratch_dir=self.scratch)
        values.update(overrides)
        return rfp.RunSettings(**values)

    def run_batch(self, pairs, **overrides):
        return rfp.filter_batch(list(pairs), self.settings(**overrides), log=self.lines.append)

    def out(self, name):
        return os.path.join(self.batch_dir, name)

    def read(self, path):
        with open(path) as fh:
            return fh.read()


class NoWindowNeeded(unittest.TestCase):

    def test_importing_the_pipeline_loads_no_qt_numpy_or_matplotlib(self):
        # A fresh interpreter: this test process may have loaded them for other tests.
        code = ("import sys; sys.path.insert(0, %r); import readsfilteringpipeline; "
                "print(sorted(m for m in sys.modules if m.split('.')[0] in ('PyQt5', 'numpy', 'matplotlib')))"
                % UTILS)
        out = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "[]")


class ABatch(Batch):

    def test_a_sample_that_fails_the_input_check_and_one_that_completes(self):
        results = self.run_batch([self.pair("bad", read1=CUT_1), self.pair("good")])

        self.assertEqual([(r.name, r.ok) for r in results], [("bad", False), ("good", True)])
        self.assertEqual(results[0].stage, "input check")
        self.assertTrue(os.path.isfile(self.out("bad_FAILED")))
        self.assertIn("1 of 2 samples completed", self.read(self.out(batch.SUMMARY_NAME)))
        self.assertEqual(self.read(self.out("good_1.fastq")), GOOD_1)
        # The failed sample has no column in the summary table.
        self.assertEqual(self.read(self.out("summaryTable.txt")).splitlines()[:2],
                         ["Statistics\tgood\t", "Original reads\t4.0\t"])
        self.assertTrue(any("Sample bad FAILED in stage input check" in l for l in self.lines))
        self.assertIn("\n\nFiltering complete on all datasets!\n", self.lines)

    def test_recoding_renames_the_outputs_and_the_marker(self):
        table = os.path.join(self.dir, "codes.txt")
        with open(table, "w") as fh:
            fh.write("bad_1.fastq\tpatient7_1.fastq\nbad_2.fastq\tpatient7_2.fastq\n"
                     "good_1.fastq\tpatient8_1.fastq\ngood_2.fastq\tpatient8_2.fastq\n")
        results = self.run_batch([self.pair("bad", read1=CUT_1), self.pair("good")],
                                 name_recoding=True, recoding_file=table)
        self.assertEqual([r.name for r in results], ["patient7", "patient8"])
        self.assertTrue(os.path.isfile(self.out("patient7_FAILED")))
        self.assertTrue(os.path.isfile(self.out("patient8_1.fastq")))

    def test_each_sample_is_announced_as_it_starts(self):
        pairs = [self.pair("a"), self.pair("b", read1=CUT_1), self.pair("c")]
        seen = []
        rfp.filter_batch(pairs, self.settings(), log=self.lines.append, on_sample=seen.append)
        self.assertEqual(seen, pairs)

    def test_it_works_in_the_scratch_folder_and_gives_the_callers_folder_back(self):
        where = []
        rfp.filter_batch([self.pair("a"), self.pair("b")], self.settings(), log=self.lines.append,
                         on_sample=lambda pair: where.append(os.getcwd()))
        self.assertEqual(where, [self.scratch, self.scratch])
        self.assertEqual(os.getcwd(), self.caller)
        self.assertEqual(os.listdir(self.caller), [])

    def test_the_callers_folder_is_given_back_when_the_batch_raises(self):
        def boom(pair):
            raise RuntimeError("boom")
        with self.assertRaises(RuntimeError):
            rfp.filter_batch([self.pair("a")], self.settings(), log=self.lines.append, on_sample=boom)
        self.assertEqual(os.getcwd(), self.caller)


class TheInputsAreCheckedFirst(Batch):
    """Today's five checks before a run (#133 decision 3), with today's dialog and detail text."""

    def problems(self, pairs=None, **overrides):
        pairs = [self.pair("a")] if pairs is None else pairs
        return [(p.text, p.detail) for p in rfp.check_inputs(pairs, self.settings(**overrides))]

    def test_good_inputs(self):
        self.assertEqual(self.problems(), [])

    def test_no_files(self):
        self.assertEqual(self.problems(pairs=[]), [(
            "No fastq files has been selected.",
            "You should select at least one paired end reads dataset.\n ")])

    def test_no_output_folder(self):
        self.assertEqual(self.problems(batch_dir=""), [(
            "An output folder should be selected.",
            "You should open the folder where all the produced output files will be saved")])

    def test_recoding_without_a_table(self):
        self.assertEqual(self.problems(name_recoding=True), [(
            "A valid recoding table should be provided",
            "It seems like you chose to recode the your sequencing data filenames but you did not provide any "
            "recoding table file.\n You should select a file reporting two tab separated columns (see manual) ")])
        self.assertEqual(self.problems(recoding_file=""), [])   # recoding off: no table needed

    def test_adapters_with_other_than_acgt(self):
        expected = [("One of the adapter contains non-canonical DNA bases",
                     "Only bases A, G, C and T are allowed in the adapter string ")]
        self.assertEqual(self.problems(adapter1="AGATCN"), expected)
        self.assertEqual(self.problems(adapter2="agat cgg"), expected)
        self.assertEqual(self.problems(adapter1="AGATCGGAAGAGC", adapter2="agatcggaagagc"), [])

    def test_host_removal_without_an_index(self):
        self.assertEqual(self.problems(host_removal=True), [(
            "A valid bowtie2 index for the human reference genome should be specified",
            "It seems like you chose to remove the human reads but no bowtie2 index for the human reference "
            "genome was specified. Please select the file ending with the suffix \"index.1.bt2\" ")])

    def test_all_problems_are_listed_in_order(self):
        texts = [t for t, _ in self.problems(pairs=[], batch_dir="", host_removal=True)]
        self.assertEqual(texts, ["No fastq files has been selected.", "An output folder should be selected.",
                                 "A valid bowtie2 index for the human reference genome should be specified"])

    def test_filter_batch_raises_before_anything_runs_or_is_written(self):
        with self.assertRaises(ValueError) as caught:
            self.run_batch([self.pair("a")], host_removal=True, adapter1="XYZ")
        self.assertIn("non-canonical DNA bases", str(caught.exception))
        self.assertIn("bowtie2 index", str(caught.exception))
        self.assertFalse(os.path.exists(self.batch_dir))
        self.assertEqual(os.listdir(self.scratch), [])
        self.assertEqual(self.lines, [])


class SharedPrefix(unittest.TestCase):
    """get_prefix moved out of the window into utils/readpairs.py (#133; genotyping's copy is #134)."""

    def test_the_four_name_patterns(self):
        import readpairs
        for name, prefix in (("/x/s1_1.fastq", "s1"), ("/x/s2_R1_001.fastq", "s2"), ("s3_1.fq", "s3"),
                             ("s4_R1_001.fq", "s4")):
            with self.subTest(name=name):
                self.assertEqual(readpairs.get_prefix(name), prefix)
        self.assertIsNone(readpairs.get_prefix("s5.fastq"))


if __name__ == "__main__":
    unittest.main()
