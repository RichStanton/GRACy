"""The headless annotation pipeline (src/scripts/utils/annotationpipeline.py), #136 / ADR-0007.

These run without Qt or the toolchain, so they run in CI (Biopython only). A genome whose FASTA file
isn't there fails in stage "gene models" when it's read, before any tool runs, the same with or
without the toolchain installed: enough to drive the batch end to end.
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
import annotationpipeline as ap  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_toolrunner import FakeInstall  # noqa: E402


class Batch(unittest.TestCase):
    """A batch folder, a scratch folder and a caller's folder, each empty to start with."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.genomes = os.path.join(self.dir, "genomes")
        self.batch_dir = os.path.join(self.dir, "out")
        self.scratch = os.path.join(self.dir, "scratch")
        self.caller = os.path.join(self.dir, "caller")
        for d in (self.genomes, self.scratch, self.caller):
            os.mkdir(d)
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.caller)
        self.addCleanup(os.environ.__setitem__, "PATH", os.environ.get("PATH", ""))
        self.lines = []

    def missing(self, name):
        """A genome path with no file behind it: fails when the stage reads it."""
        return os.path.join(self.genomes, name)

    def settings(self, **overrides):
        values = dict(batch_dir=self.batch_dir, installation_directory=REPO + "/", scratch_dir=self.scratch)
        values.update(overrides)
        return ap.RunSettings(**values)

    def run_batch(self, genomes, on_sample=None, **overrides):
        return ap.annotate_batch(list(genomes), self.settings(**overrides), log=self.lines.append,
                                 on_sample=on_sample)

    def out(self, name):
        return os.path.join(self.batch_dir, name)


class NoWindowNeeded(unittest.TestCase):

    def test_importing_the_pipeline_loads_no_qt(self):
        # A fresh interpreter: this test process may have loaded Qt for other tests.
        code = ("import sys; sys.path.insert(0, %r); import annotationpipeline; "
                "print(sorted(m for m in sys.modules if m.split('.')[0] in ('PyQt5', 'matplotlib')))" % UTILS)
        out = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "[]")


class ABatch(Batch):

    def test_a_failed_genome_and_the_batch_carries_on(self):
        results = self.run_batch([self.missing("g1.fasta"), self.missing("g2.fasta")])
        self.assertEqual([(r.name, r.ok, r.stage) for r in results],
                         [("g1.fasta", False, "gene models"), ("g2.fasta", False, "gene models")])
        self.assertTrue(os.path.isfile(self.out("g1.fasta_FAILED")))
        self.assertTrue(os.path.isfile(self.out("g2.fasta_FAILED")))
        self.assertTrue(os.path.isfile(self.out("g1.fasta_logFile.txt")))
        with open(self.out(batch.SUMMARY_NAME)) as fh:
            self.assertIn("0 of 2 samples completed", fh.read())
        self.assertTrue(any("Genome g1.fasta FAILED in stage gene models" in l for l in self.lines))
        self.assertEqual(self.lines[-1], "\n\nAnnotations completed!\n")

    def test_a_completed_genomes_result_has_its_log(self):
        # #162: recorded with batch.record_success, as every other module's completed samples are.
        # A completed genome needs the toolchain, so the genome is a stand-in that sets up its context
        # as the real one does; the batch's recording is what's tested.
        def completed(genome, ctx, settings, log, outputFolder, on_sample=None):
            ctx.name = "g.fasta"
            ctx.sample_dir = outputFolder
            ctx.logFile = open(os.path.join(outputFolder, "g.fasta_logFile.txt"), "w")
            ctx.files.append(ctx.logFile)
        real = ap._annotate_genome
        ap._annotate_genome = completed
        self.addCleanup(setattr, ap, "_annotate_genome", real)
        results = self.run_batch([self.missing("g.fasta")])
        self.assertEqual([(r.name, r.ok, r.log) for r in results], [("g.fasta", True, self.out("g.fasta_logFile.txt"))])

    def test_the_genomes_run_in_selection_order(self):
        results = self.run_batch([self.missing("zeta.fasta"), self.missing("alpha.fasta")])
        self.assertEqual([r.name for r in results], ["zeta.fasta", "alpha.fasta"])

    def test_each_genome_is_announced_first(self):
        seen = []

        def on_sample(genome):   # before anything else: no log file and no start line yet
            seen.append((genome, os.path.exists(self.out(os.path.basename(genome) + "_logFile.txt")), len(self.lines)))
        b, a = self.missing("b.fasta"), self.missing("a.fasta")
        self.run_batch([b, a], on_sample=on_sample)
        self.assertEqual([(g, exists) for g, exists, _ in seen], [(b, False), (a, False)])
        self.assertEqual(seen[0][2], 0)
        self.assertEqual(self.lines[0], "Starting annotation on sample b.fasta....\n")

    def test_it_works_in_the_scratch_folder_and_gives_the_callers_folder_back(self):
        self.run_batch([self.missing("g.fasta")])
        self.assertEqual(os.getcwd(), self.caller)
        self.assertEqual(os.listdir(self.caller), [])
        # The gene-model files are opened where the pipeline works; a failed genome's stay there, with
        # input/, where its copy goes (#160; empty: the genome isn't there to copy).
        self.assertEqual(sorted(os.listdir(self.scratch)),
                         ["g.fasta_annotation.gff", "g.fasta_annotationWarnings.txt", "g.fasta_cds.fasta",
                          "g.fasta_proteins.fasta", "input"])

    def test_the_callers_folder_is_given_back_when_the_batch_raises(self):
        def stop(genome):   # Ctrl-C still stops the run: the batch catches only Exception
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.run_batch([self.missing("g.fasta")], on_sample=stop)
        self.assertEqual(os.getcwd(), self.caller)

    def test_annotate_genome_raises_what_failed_it(self):
        with self.assertRaises(FileNotFoundError):
            ap.annotate_genome(self.missing("g.fasta"), self.settings(), log=self.lines.append)
        self.assertEqual(os.getcwd(), self.caller)
        self.assertTrue(os.path.isfile(self.out("g.fasta_logFile.txt")))


class TheInputsAreCheckedFirst(Batch):
    """Today's two checks before a run (#136 decision 3), in today's order, with today's texts."""

    FILES = ("No genome files has been selected.",
             "You should select at least one genome sequence to annotate in fasta format.\n ")
    OUTPUT = ("An output folder should be selected.",
              "You should open the folder where all the produced output files will be saved")

    def problems(self, genomes=None, **overrides):
        genomes = [self.missing("g.fasta")] if genomes is None else genomes
        return [(p.text, p.detail) for p in ap.check_inputs(genomes, self.settings(**overrides))]

    def test_good_inputs(self):
        self.assertEqual(self.problems(), [])

    def test_a_blank_output_folder_is_no_folder(self):
        # #150: the entry's placeholder isn't text, so "" (or spaces) is the only "no folder".
        for blank in ("", "   "):
            with self.subTest(batch_dir=blank):
                self.assertEqual([t for t, _ in self.problems(batch_dir=blank)], ["An output folder should be selected."])
        self.assertEqual(self.problems(batch_dir="results"), [])

    def test_each_check_and_their_order(self):
        self.assertEqual(self.problems(genomes=[]), [self.FILES])
        self.assertEqual(self.problems(batch_dir=""), [self.OUTPUT])
        self.assertEqual(self.problems(genomes=[], batch_dir=""), [self.FILES, self.OUTPUT])

    def test_annotate_batch_raises_before_anything_runs_or_is_written(self):
        with self.assertRaises(ValueError) as caught:
            self.run_batch([], batch_dir="")
        self.assertIn("No genome files", str(caught.exception))
        self.assertIn("output folder", str(caught.exception))
        self.assertFalse(os.path.exists(self.out("")) and os.listdir(self.batch_dir))
        self.assertEqual(os.listdir(self.scratch), [])
        self.assertEqual(self.lines, [])


class Runner:
    """Records the tools it's asked to run, and runs none."""

    def __init__(self):
        self.calls = []

    def run(self, *args, **kwargs):
        self.calls.append(args)


class OneLocusCanStopTheRest(Batch):
    """Today's loop over the loci ends early when a negative-strand gene's downstream start-codon search
    meets a stop codon: that `break` (master's annotationQt.py line 453) sits outside the search's own
    loop. The move keeps it: the locus returns True and the loop stops (#136). Fixing it is #167."""

    def test_the_loci_after_the_one_that_stops_are_skipped(self):
        install = os.path.join(self.dir, "install") + "/"
        db = install + "src/scripts/annotation/proteinDB/"
        os.makedirs(db)
        for locus in ("UL1", "UL2", "UL3"):
            open(db + locus + "_models.fasta", "w").close()
        genome = os.path.join(self.genomes, "g.fasta")
        with open(genome, "w") as fh:
            fh.write(">g\nACGT\n")
        order = [f for f in os.listdir(db) if f.endswith("_models.fasta")]
        seen = []

        def locus(f, *args):
            seen.append(f)
            return True if f == order[1] else None
        self.patch_locus(locus)
        ap._gene_models(batch.SampleContext("g.fasta"), genome, [], "g.fasta", None, None, None, None,
                        Runner(), install, self.lines.append)
        self.assertEqual(seen, order[:2])

    def test_a_genome_with_no_fasta_records_still_reaches_its_first_tool(self):
        # Master read the sequence only inside the locus, after makeblastdb had rejected the file: the
        # failure is makeblastdb's, in stage "gene models" (the smoke test's broken.fasta), not an
        # UnboundLocalError from passing the sequence in. Since #160 makeblastdb runs once, before the
        # loop; this runner doesn't reject the file, so the loop is reached.
        install = os.path.join(self.dir, "install") + "/"
        db = install + "src/scripts/annotation/proteinDB/"
        os.makedirs(db)
        open(db + "UL1_models.fasta", "w").close()
        genome = os.path.join(self.genomes, "broken.fasta")
        with open(genome, "w") as fh:
            fh.write("this is not a FASTA file\n")
        seen = []
        self.patch_locus(lambda f, *args: seen.append(f))
        runner = Runner()
        ap._gene_models(batch.SampleContext("broken.fasta"), genome, [], "broken.fasta", None, None, None, None,
                        runner, install, self.lines.append)
        self.assertEqual(runner.calls, [("makeblastdb", "-dbtype", "nucl", "-in", genome)])
        self.assertEqual(seen, ["UL1_models.fasta"])

    def patch_locus(self, fake):
        old = ap._annotate_locus
        ap._annotate_locus = fake
        self.addCleanup(setattr, ap, "_annotate_locus", old)

    def test_only_that_one_place_stops_the_loop(self):
        with open(os.path.join(UTILS, "annotationpipeline.py")) as fh:
            self.assertEqual(fh.read().count("return True"), 1)


class TheGenomeIsUsedAsACopy(Batch):
    """#160: makeblastdb wrote its BLAST database beside the user's genome (failing every genome if that
    folder is read-only), once per locus. Every tool now gets a copy in the scratch folder's input/
    subfolder, and the database is built once per genome. With a fake installation whose tools record
    their arguments, and the loci replaced by a recorder (their work needs the real tools)."""

    LOCI = ("UL1_models.fasta", "UL2_models.fasta")

    def setUp(self):
        super().setUp()
        self.inst = FakeInstall()
        self.addCleanup(self.inst.cleanup)
        self.calls = os.path.join(self.dir, "calls.txt")
        record = 'echo "$(basename "$0") $*" >> %s' % self.calls
        for tool in ("makeblastdb", "tblastn", "exonerate"):
            self.inst.tool("conda", tool, record)
        # The lncRNA step (python3 lncRNA_annotation.py) writes its two outputs where it runs.
        self.inst.tool("conda", "python", record + "\ntouch lncRNA140875_lncrna_seqs.fasta lncRNA140875_lncrna_gff3.gff")
        db = os.path.join(self.inst.root, "src", "scripts", "annotation", "proteinDB")
        os.makedirs(db)
        for name in self.LOCI + ("lncRNAs.fasta",):
            open(os.path.join(db, name), "w").close()
        self.genome = os.path.join(self.genomes, "g.fasta")
        with open(self.genome, "w") as fh:
            fh.write(">g\nACGT\n")
        self.loci = []

        def locus(f, genomeName, *args):
            self.loci.append((f, genomeName, os.path.isfile(genomeName)))
        old = ap._annotate_locus
        ap._annotate_locus = locus
        self.addCleanup(setattr, ap, "_annotate_locus", old)

    def run_it(self):
        results = self.run_batch([self.genome], installation_directory=self.inst.dir)
        self.assertEqual([(r.name, r.ok) for r in results], [("g.fasta", True)], self.lines)
        with open(self.calls) as fh:
            return [line.split() for line in fh]

    def test_no_tool_gets_the_users_genome(self):
        calls = self.run_it()
        copy = os.path.join("input", "g.fasta")
        self.assertEqual([c for c in calls if c[0] == "makeblastdb"], [["makeblastdb", "-dbtype", "nucl", "-in", copy]])
        lncrna = [c for c in calls if c[0] == "python"]
        self.assertEqual(len(lncrna), 1)
        self.assertEqual(lncrna[0][lncrna[0].index("-i") + 1], copy)
        self.assertEqual(sorted(self.loci), [(f, copy, True) for f in self.LOCI])   # tblastn -db, exonerate
        for c in calls:
            self.assertNotIn(self.genome, c)
        self.assertEqual(os.listdir(self.genomes), ["g.fasta"])

    def test_the_outputs_are_named_after_the_users_file(self):
        self.run_it()
        self.assertEqual(sorted(n for n in os.listdir(self.batch_dir) if not n.endswith(("_logFile.txt", "_tools.log"))),
                         [batch.SUMMARY_NAME, "g.fasta_annotation.gff", "g.fasta_annotationWarnings.txt",
                          "g.fasta_cds.fasta", "g.fasta_proteins.fasta"])
        self.assertFalse(os.path.exists(os.path.join(self.scratch, "input")))   # the copy goes when the genome is done


class ReverseComplement(unittest.TestCase):
    """Moved unchanged from the window (#136 decision 2); today's behaviour, pinned."""

    def test_bases_are_complemented_and_reversed(self):
        self.assertEqual(ap.reverse_complement("AACGT"), "ACGTT")

    def test_lower_case_comes_back_upper_case(self):
        self.assertEqual(ap.reverse_complement("aacgt"), "ACGTT")

    def test_anything_else_becomes_n(self):
        self.assertEqual(ap.reverse_complement("ARN-y"), "NNNNT")

    def test_empty(self):
        self.assertEqual(ap.reverse_complement(""), "")


class CheckCds(unittest.TestCase):
    """Moved unchanged from the window (#136 decision 2); today's behaviour, pinned. (Nothing calls it.)"""

    def test_a_stop_codon_inside(self):
        self.assertEqual(ap.check_cds("ATGTAAAAATGA"), "Stop codon in CDS")

    def test_the_last_codon_isnt_checked(self):
        self.assertIsNone(ap.check_cds("ATGAAATAA"))

    def test_a_length_not_a_multiple_of_three(self):
        self.assertEqual(ap.check_cds("ATGAAAA"), "Not multiple of 3 coding sequence length")

    def test_a_stop_codon_wins_over_the_length(self):
        self.assertEqual(ap.check_cds("ATGTGAA"), "Stop codon in CDS")


if __name__ == "__main__":
    unittest.main()
