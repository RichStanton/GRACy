"""The headless genotyping pipeline (src/scripts/utils/genotypingpipeline.py), #134 / ADR-0007.

These run without Qt, numpy, matplotlib or the toolchain, so they run in CI: a sample whose reads fail
the input check (#86) fails before any tool runs, which is enough to drive the batch end to end.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from Bio.Seq import Seq

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UTILS = os.path.join(REPO, "src", "scripts", "utils")
sys.path.insert(0, UTILS)

import batch  # noqa: E402
import genotypingpipeline as gp  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_toolrunner import FakeInstall, toolrunner  # noqa: E402

GOOD_1 = "@r1/1\nACGT\n+\nIIII\n"
GOOD_2 = "@r1/2\nACGT\n+\nIIII\n"
CUT_1 = "@r1/1\nACGT\n"   # cut off after the sequence line: fails the input check
DB = os.path.join(REPO, "src", "scripts", "genotyping", "kmerDB", "mainDB_seqs_filtered.txt")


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
        values = dict(batch_dir=self.batch_dir, db_file=DB, min_reads=10, detection_threshold=0.02, threads=8,
                      installation_directory=REPO + "/", scratch_dir=self.scratch)
        values.update(overrides)
        return gp.RunSettings(**values)

    def run_batch(self, pairs, on_sample=None, **overrides):
        return gp.genotype_batch(list(pairs), self.settings(**overrides), log=self.lines.append,
                                 on_sample=on_sample)

    def out(self, name):
        return os.path.join(self.batch_dir, name)


class NoWindowNeeded(unittest.TestCase):

    def test_importing_the_pipeline_loads_no_qt_or_matplotlib(self):
        # numpy is no longer checked: Biopython's SeqIO imports it itself since 1.80-odd (the app
        # env's 1.86, #193), so the pipeline can't avoid it. What matters is no window code.
        code = ("import sys; sys.path.insert(0, %r); import genotypingpipeline; "
                "print(sorted(m for m in sys.modules if m.split('.')[0] in ('PyQt5', 'matplotlib')))"
                % UTILS)
        out = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "[]")



class OneSample(Batch):
    """#234: genotype_one runs one sample as the batch does, returning its SampleResult, so the
    one-command runner records each sample as the window does (marker, stage, warnings)."""

    def test_a_failed_sample_gets_its_marker_and_stage(self):
        result = gp.genotype_one(self.pair("broken"), self.settings(), log=self.lines.append)
        self.assertEqual((result.name, result.ok, result.stage), ("broken", False, "input check"))
        self.assertEqual(result.marker, self.out("broken_1_FAILED"))
        self.assertTrue(os.path.isfile(result.marker))
        self.assertTrue(any("Sample broken FAILED in stage input check" in l for l in self.lines))
        self.assertEqual(os.getcwd(), self.caller)

    def test_a_completed_sample_keeps_its_warnings(self):
        def completed(dataset, ctx, settings, log, outputFolder):
            ctx.name = "a"
            ctx.sample_dir = outputFolder
            ctx.logFile = open(os.path.join(outputFolder, "a_1_logFile.txt"), "w")
            ctx.files.append(ctx.logFile)
            ctx.warnings.append("likely mixed infection")
        real = gp._genotype_sample
        gp._genotype_sample = completed
        self.addCleanup(setattr, gp, "_genotype_sample", real)
        os.makedirs(self.batch_dir)
        result = gp.genotype_one(self.pair("a"), self.settings())
        self.assertEqual((result.name, result.ok, result.warnings), ("a", True, ["likely mixed infection"]))
        self.assertEqual(os.getcwd(), self.caller)

    def test_the_batch_runs_each_sample_through_it(self):
        seen = []
        real = gp.genotype_one

        def spy(pair, settings, log=print):
            seen.append(pair)
            return real(pair, settings, log)
        gp.genotype_one = spy
        self.addCleanup(setattr, gp, "genotype_one", real)
        a, b = self.pair("a"), self.pair("b")
        self.run_batch([b, a])
        self.assertEqual(seen, [a, b])

class ABatch(Batch):

    def test_samples_that_fail_the_input_check_and_the_batch_carries_on(self):
        results = self.run_batch([self.pair("broken"), self.pair("other")])
        self.assertEqual([(r.name, r.ok, r.stage) for r in results],
                         [("broken", False, "input check"), ("other", False, "input check")])
        self.assertTrue(os.path.isfile(self.out("broken_1_FAILED")))
        self.assertTrue(os.path.isfile(self.out("other_1_FAILED")))
        with open(self.out(batch.SUMMARY_NAME)) as fh:
            self.assertIn("0 of 2 samples completed", fh.read())
        self.assertTrue(any("Sample broken FAILED in stage input check" in l for l in self.lines))
        self.assertEqual(self.lines[-1], "\n\nGenotyping complete!")

    def test_a_completed_samples_result_has_its_log(self):
        # #151: recorded with batch.record_success, as every other module's completed samples are.
        # A completed sample needs the toolchain, so the sample is a stand-in that sets up its
        # context as the real one does; the batch's recording is what's tested.
        def completed(dataset, ctx, settings, log, outputFolder):
            ctx.name = "a"
            ctx.sample_dir = outputFolder
            ctx.logFile = open(os.path.join(outputFolder, "a_1_logFile.txt"), "w")
            ctx.files.append(ctx.logFile)
        real = gp._genotype_sample
        gp._genotype_sample = completed
        self.addCleanup(setattr, gp, "_genotype_sample", real)
        results = self.run_batch([self.pair("a")])
        self.assertEqual([(r.name, r.ok, r.log) for r in results], [("a", True, self.out("a_1_logFile.txt"))])

    def test_the_pairs_run_in_sorted_order(self):
        pairs = [self.pair("zeta"), self.pair("alpha"), self.pair("mid")]
        results = self.run_batch(pairs)
        self.assertEqual([r.name for r in results], ["alpha", "mid", "zeta"])

    def test_each_sample_is_announced_first(self):
        seen = []

        def on_sample(pair):   # before anything else in the sample: no marker or log yet
            seen.append((pair, os.path.exists(self.out(os.path.basename(pair[0])[:-6] + "_logFile.txt"))))
        a, b = self.pair("a"), self.pair("b")
        self.run_batch([b, a], on_sample=on_sample)
        self.assertEqual(seen, [(a, False), (b, False)])

    def test_it_works_in_the_scratch_folder_and_gives_the_callers_folder_back(self):
        self.run_batch([self.pair("a")])
        self.assertEqual(os.getcwd(), self.caller)
        self.assertEqual(os.listdir(self.caller), [])
        # A failed sample's IDCard was opened in the scratch folder, where the pipeline works.
        self.assertIn("a_1_IDCard.txt", os.listdir(self.scratch))

    def test_the_callers_folder_is_given_back_when_the_batch_raises(self):
        def boom(pair):
            raise RuntimeError("boom")
        with self.assertRaises(RuntimeError):
            self.run_batch([self.pair("a")], on_sample=boom)
        self.assertEqual(os.getcwd(), self.caller)


class TheInputsAreCheckedFirst(Batch):
    """Today's three checks before a run (#134 decision 3), with today's dialog and detail text."""

    def problems(self, pairs=None, **overrides):
        pairs = [self.pair("a")] if pairs is None else pairs
        return [(p.text, p.detail) for p in gp.check_inputs(pairs, self.settings(**overrides))]

    def test_good_inputs(self):
        self.assertEqual(self.problems(), [])

    def test_a_blank_output_folder_is_no_folder(self):
        # #150: the entry's placeholder isn't text, so "" (or spaces) is the only "no folder".
        for blank in ("", "   "):
            with self.subTest(batch_dir=blank):
                self.assertEqual([t for t, _ in self.problems(batch_dir=blank)], ["An output folder should be selected."])
        self.assertEqual(self.problems(batch_dir="results"), [])

    def test_no_files(self):
        self.assertEqual(self.problems(pairs=[]), [(
            "No fastq files has been selected.", "You should select at least one paired end reads dataset.\n ")])

    def test_no_output_folder(self):
        self.assertEqual(self.problems(batch_dir=""), [(
            "An output folder should be selected.",
            "You should open the folder where all the produced output files will be saved")])

    def test_no_database_name(self):
        db_folder = os.path.join(REPO, "src", "scripts", "genotyping", "kmerDB") + "/"
        self.assertEqual(self.problems(db_file=db_folder), [(
            "A kmer database should be selected.",
            "You should open the file containing the Kmer database (usually mainDB_seqs_filtered.txt within the "
            "GRACy the distribution")])

    def test_a_database_that_doesnt_exist(self):
        # #151: a typo'd or moved database failed every sample late, at open().
        missing = os.path.join(self.dir, "nope", "myDB.txt")
        self.assertEqual(self.problems(db_file=missing), [(
            "The kmer database file can't be found.",
            "There is no file at %s.\nChoose the database with \"Change DB\"." % missing)])
        with self.assertRaises(ValueError):
            self.run_batch([self.pair("a")], db_file=missing)
        self.assertFalse(os.path.exists(self.batch_dir))
        self.assertEqual(self.lines, [])

    def test_fewer_than_one_thread(self):
        # #149: the threads setting now reaches jellyfish -t and bowtie2 -p, which need at least one.
        for threads in (0, -2):
            with self.subTest(threads=threads):
                self.assertEqual(self.problems(threads=threads), [(
                    "The number of threads should be at least 1.",
                    "Number of threads is %d. Nothing was run." % threads)])
        self.assertEqual(self.problems(threads=1), [])

    def test_genotype_batch_raises_before_anything_runs_or_is_written(self):
        with self.assertRaises(ValueError) as caught:
            self.run_batch([], batch_dir="")
        self.assertIn("No fastq files", str(caught.exception))
        self.assertIn("output folder", str(caught.exception))
        self.assertEqual(os.listdir(self.scratch), [])
        self.assertEqual(self.lines, [])


class TheThreadsAndHashSize(Batch):
    """#149: the window's threads setting did nothing: jellyfish count had -t 8 hard-coded and bowtie2
    ran on one thread. It now reaches both. jellyfish's -s is a fixed 100M (it was 6G, which peaked at
    ~9 GB): only the initial hash size, doubled as needed, so the counts don't change (and since #249
    one count covers both mates, so there's no merge for a doubling to break). With a fake
    installation whose tools record their arguments; the sample fails after the counting, on the fake
    tools' empty outputs, which is far enough."""

    def setUp(self):
        super().setUp()
        self.inst = FakeInstall()
        self.addCleanup(self.inst.cleanup)
        self.calls = os.path.join(self.dir, "calls.txt")
        record = 'echo "$(basename "$0") $*" >> %s' % self.calls
        env = lambda tool: toolrunner.TOOLS[tool][0]  # noqa: E731   each fake where the runner runs it
        self.inst.tool(env("bowtie2"), "bowtie2", record)
        self.inst.tool(env("jellyfish"), "jellyfish", record)
        self.inst.tool(env("fastuniq"), "fastuniq", record + '\ntouch "$6" "$8"')   # -i list -t q -o <1> -p <2>
        self.inst.tool(env("samtools"), "samtools", record + '\necho "ref\t1\t10"')   # depth: one position, depth 10
        self.db = os.path.join(self.dir, "db.txt")
        with open(self.db, "w") as fh:
            fh.write("gene\tgenotype\tkmers\nul1\tG1\tACGTACGTACGTACGTA\n")

    def calls_for(self, threads):
        self.run_batch([self.pair("a", read1=GOOD_1)], installation_directory=self.inst.dir, db_file=self.db,
                       threads=threads)
        with open(self.calls) as fh:
            return [line.split() for line in fh]

    def test_jellyfish_and_bowtie2_get_the_threads(self):
        calls = self.calls_for(3)
        # One count over both mates, nothing merged (#249: two counts, then a merge that failed when
        # the mates' hashes had doubled to different sizes).
        counts = [c for c in calls if c[:2] == ["jellyfish", "count"]]
        self.assertEqual(len(counts), 1)
        self.assertEqual(counts[0][counts[0].index("-t") + 1], "3")
        self.assertEqual(counts[0][counts[0].index("-s") + 1], "100M")
        self.assertEqual(counts[0][-4:-2], ["a_1_noDup_1.fq", "a_2_noDup_2.fq"])
        self.assertEqual([c for c in calls if c[:2] == ["jellyfish", "merge"]], [])
        bowtie2 = [c for c in calls if c[0] == "bowtie2"]
        self.assertEqual(len(bowtie2), 1)
        self.assertEqual(bowtie2[0][bowtie2[0].index("-p") + 1], "3")


REAL_JELLYFISH = os.path.join(REPO, "src", toolrunner.TOOLS["jellyfish"][0], "bin", "jellyfish")
MERLIN_READS = os.path.join(REPO, "testDataset", "reads", "merlin_%d.fastq")


@unittest.skipUnless(os.path.isfile(REAL_JELLYFISH), "jellyfish not installed (%s)" % REAL_JELLYFISH)
class UnevenMatesCount(Batch):
    """#249: genotyping counted each mate with its own `jellyfish count`, then merged the two. jellyfish
    doubles a hash as it fills (#149's 100M is only the starting size), and `jellyfish merge` refuses
    hashes of different sizes, so a sample whose mates doubled differently failed in "k-mer counting"
    (a 5.98 M-pair clinical sample: 2^27 vs 2^28). Here with the real jellyfish, a 1k starting hash and
    mates of 1,000 and 10,000 reads (fastuniq's output, faked): it must complete, with the same ID card
    as with 100M, where nothing doubles."""

    def setUp(self):
        super().setUp()
        self.inst = FakeInstall()
        self.addCleanup(self.inst.cleanup)
        env = lambda tool: toolrunner.TOOLS[tool][0]  # noqa: E731
        self.inst.tool(env("jellyfish"), "jellyfish", 'exec %s "$@"' % REAL_JELLYFISH)
        self.inst.tool(env("bowtie2"), "bowtie2", ":")
        self.inst.tool(env("samtools"), "samtools", 'echo "ref\t1\t10"')   # depth: coverage 10
        mates = []
        for mate, reads in ((1, 1000), (2, 10000)):
            path = os.path.join(self.dir, "dedup_%d.fq" % mate)
            with open(MERLIN_READS % mate) as src, open(path, "w") as out:
                for i, line in enumerate(src):
                    if i >= 4 * reads:
                        break
                    out.write(line)
            mates.append(path)
        self.inst.tool(env("fastuniq"), "fastuniq", 'cp %s "$6"; cp %s "$8"' % tuple(mates))
        self.addCleanup(setattr, gp, "JELLYFISH_HASH_SIZE", gp.JELLYFISH_HASH_SIZE)

    def id_card(self, hash_size, name, db_file=DB):
        gp.JELLYFISH_HASH_SIZE = hash_size
        self.batch_dir = os.path.join(self.dir, name)
        [result] = self.run_batch([self.pair("s", read1=GOOD_1)], installation_directory=self.inst.dir, threads=1,
                                  db_file=db_file)
        if not result.ok:
            with open(result.marker) as fh:
                self.fail(fh.read())
        with open(self.out("s_1_IDCard.txt")) as fh:
            return fh.read()

    def test_mates_that_double_differently_still_genotype_with_the_same_counts(self):
        roomy = self.id_card("100M", "roomy")
        self.assertIn("\t", roomy)   # some genotype called: the comparison means something
        self.assertEqual(self.id_card("1k", "tiny"), roomy)

    def test_a_call_on_too_few_of_its_kmers_leaves_the_id_card_and_is_named_in_the_log(self):
        """#254: a genotype is kept only on enough of its own k-mers. GX, made up for ul74, holds all of
        G5's k-mers among 49 times as many random ones: it matches G5's reads (the detection threshold
        alone would call it, as it did) on under 1% of its k-mers, so it is dropped and G5 is alone."""
        import random
        rng = random.Random(254)
        with open(DB) as src:
            lines = src.read().splitlines()
        g5 = [l.split("\t")[2] for l in lines if l.startswith("ul74\tG5\t")][0].strip(",").split(",")
        made_up = g5 + ["".join(rng.choice("ACGT") for _ in range(17)) for _ in range(49 * len(g5))]
        db = os.path.join(self.dir, "with_gx.txt")
        with open(db, "w") as out:
            out.write("\n".join(lines + ["ul74\tGX\t" + ",".join(made_up)]) + "\n")
        gp.JELLYFISH_HASH_SIZE = "100M"
        self.batch_dir = os.path.join(self.dir, "gx")
        [result] = self.run_batch([self.pair("s", read1=GOOD_1)], installation_directory=self.inst.dir, threads=1,
                                  db_file=db, min_kmer_coverage=0.05)
        self.assertTrue(result.ok)
        with open(self.out("s_1_IDCard.txt")) as fh:
            ul74 = [l for l in fh.read().splitlines() if l.startswith("ul74")][0].split("\t")
        self.assertEqual(ul74[1:3], ["G5", "1.0"])
        self.assertNotIn("GX", ul74)
        with open(self.out("s_1_logFile.txt")) as fh:
            dropped = [l for l in fh.read().splitlines() if "dropped" in l]
        self.assertEqual(len(dropped), 1)
        self.assertRegex(dropped[0], r"^ul74: GX dropped, k-mer coverage 0\.005 \(150 of %d k-mers\), below 0\.05$"
                         % len(made_up))
        self.assertIn(dropped[0], [line.strip() for line in self.lines])   # the window shows it too

    def test_a_kmer_counts_whichever_strand_the_database_holds_it_on(self):
        """#249: `jellyfish merge` wrote a hash not marked canonical, though both counts were `-C`, so a
        query found a database k-mer only if it was written in canonical form: about half were never
        counted (smoke merlin, rl6: 25 k-mers matched, 47 since). The database with every k-mer
        reverse-complemented must give the same ID card."""
        flipped = os.path.join(self.dir, "flipped_db.txt")
        with open(DB) as src, open(flipped, "w") as out:
            out.write(src.readline())
            for line in src:
                gene, genotype, kmers = line.rstrip("\n").split("\t")
                out.write("%s\t%s\t%s\n" % (gene, genotype, ",".join(
                    str(Seq(k).reverse_complement()) if k else k for k in kmers.split(","))))
        as_is = self.id_card("100M", "as_is")
        self.assertIn("\t", as_is)   # some genotype called: the comparison means something
        self.assertEqual(self.id_card("100M", "flipped", db_file=flipped), as_is)


class MovedHelpers(unittest.TestCase):

    def test_the_hypervariable_loci_in_order(self):
        self.assertEqual(gp.orderedHyperLoci, ["rl5a", "rl6", "rl12", "rl13", "ul1", "ul9", "ul11", "ul20", "ul73",
                                               "ul74", "ul120", "ul139", "ul146"])

    def test_collect_kmers(self):
        self.assertEqual(gp.collectKmers("ABCDE", 3), ["ABC", "BCD", "CDE"])


class TheReadsKmers(unittest.TestCase):
    """#175: every k-mer of every read, both orientations, was kept with its reads: millions of keys
    the garbage collector walked (the window's stalls), though only the database's are looked up. Now
    only the wanted k-mers are kept, with the same reads in the same order."""

    READS = {"r1.fq": [("a", "ACGTACGGTTCA"), ("b", "TTTTACGTACGG")], "r2.fq": [("c", "CCGTACGTAAAC"), ("a", "TGAACCGTACGT")]}

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.files = []
        for name, reads in self.READS.items():
            self.files.append(os.path.join(self.dir, name))
            with open(self.files[-1], "w") as fh:
                fh.write("".join("@%s\n%s\n+\n%s\n" % (rid, seq, "I" * len(seq)) for rid, seq in reads))

    def full_index(self, k):
        """Today's dict: every k-mer of every read and of its reverse complement, with its reads."""
        from Bio import SeqIO
        index = {}
        for path in self.files:
            for record in SeqIO.parse(path, "fastq"):
                for seq in (str(record.seq), str(record.seq.reverse_complement())):
                    for kmer in gp.collectKmers(seq, k):
                        index.setdefault(kmer, []).append(str(record.id))
        return index

    def test_only_the_wanted_kmers_are_kept_with_the_same_reads_in_order(self):
        full = self.full_index(5)
        wanted = {"ACGTA", "TACGT", "CGTAC", "GTACG", "AAAAA", "GGTTC", "GAACC"}
        got = gp._reads_kmers(self.files, wanted, 5)
        self.assertEqual(got, {k: v for k, v in full.items() if k in wanted})
        self.assertNotIn("AAAAA", got)   # wanted but in no read
        self.assertGreater(len(full), len(got))
        self.assertEqual(got["ACGTA"], full["ACGTA"])
        self.assertGreater(len(got["ACGTA"]), 2)   # several reads, both files, both orientations

    def test_the_database_and_its_reverse_complements_are_wanted(self):
        db = {("ul1", "G1"): ["ACGTT", "GGGCC"], ("ul9", "G2"): ["AACCG"]}
        self.assertEqual(gp._wanted_kmers(db), {"ACGTT", "AACGT", "GGGCC", "GGCCC", "AACCG", "CGGTT"})


if __name__ == "__main__":
    unittest.main()
