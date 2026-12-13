"""Stage 6 lists the parts of a delivered genome that few reads cover (#297).

A stretch that one or two reads cover has ordinary bases in the genome, not N, so a thin genome looked
complete: merlin at 19-fold had 2 wrong bases and no warning. The genome itself is unchanged; beside it
now go a list of its **low-coverage stretches** (under 10 reads) and a copy with those bases as N.
"""

import io
import os
import random
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
sys.path.insert(0, os.path.join(REPO, "tests"))

import lowcoverage  # noqa: E402
import test_pileupcap  # noqa: E402
import toolrunner  # noqa: E402

assemblypipeline = test_pileupcap.assemblypipeline


def depths(*runs):
    """(reads, bases) runs as one depth per base."""
    return [reads for reads, bases in runs for _ in range(bases)]


class ThinStretches(unittest.TestCase):

    def test_9_reads_are_thin_and_10_are_not(self):
        self.assertEqual(lowcoverage.thin_stretches(depths((30, 200), (9, 5), (10, 5), (30, 200))), [(200, 205, 9)])

    def test_each_stretch_has_its_lowest_depth(self):
        # 0-based start, end not included, as BED has them
        self.assertEqual(lowcoverage.thin_stretches(depths((30, 200), (9, 3), (2, 1), (8, 3), (30, 10), (0, 4), (30, 200))),
                         [(200, 207, 2), (217, 221, 0)])

    def test_under_100_bases_at_an_end_is_reads_running_out(self):
        self.assertEqual(lowcoverage.thin_stretches(depths((3, 99), (30, 500), (3, 99))), [])
        self.assertEqual(lowcoverage.thin_stretches(depths((3, 100), (30, 500), (3, 100))), [(0, 100, 3), (600, 700, 3)])
        self.assertEqual(lowcoverage.thin_stretches(depths((30, 1), (3, 50), (30, 500))), [(1, 51, 3)])   # not at the end

    def test_a_genome_no_read_covers(self):
        self.assertEqual(lowcoverage.thin_stretches([0] * 500), [(0, 500, 0)])

    def test_nothing_thin(self):
        self.assertEqual(lowcoverage.thin_stretches([10] * 500), [])


class TwoReadSets(unittest.TestCase):

    def test_the_higher_depth_counts_not_the_sum(self):
        # By default the fill reads are the assembly reads before deduplication: adding would count twice.
        self.assertEqual(lowcoverage.higher([6, 0, 30, 2], [6, 12, 1, 3]), [6, 12, 30, 3])


class TheFiles(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="low297_")
        self.addCleanup(shutil.rmtree, self.dir)
        self.genome = os.path.join(self.dir, "s_genome.fasta")
        self.seq = "ACGTTGCATC" * 30
        with open(self.genome, "w") as fh:
            fh.write(">finalScaffold_s\n%s\n" % self.seq)

    def read(self, name):
        with open(os.path.join(self.dir, name)) as fh:
            return fh.read()

    def test_names(self):
        self.assertEqual(lowcoverage.output_paths("/batch/s_genome.fasta"),
                         ("/batch/s_lowCoverage.bed", "/batch/s_genome_masked.fasta"))

    def test_the_list_and_the_masked_copy(self):
        lowcoverage.write_files(self.genome, [(100, 105, 3), (290, 300, 0)])
        self.assertEqual(self.read("s_lowCoverage.bed"),
                         "finalScaffold_s\t100\t105\t3\nfinalScaffold_s\t290\t300\t0\n")
        header, masked = self.read("s_genome_masked.fasta").split("\n", 1)
        masked = masked.replace("\n", "")
        self.assertEqual(header, ">finalScaffold_s_masked")
        self.assertEqual(masked, self.seq[:100] + "N" * 5 + self.seq[105:290] + "N" * 10)
        self.assertEqual(len(masked), len(self.seq))

    def test_nothing_thin_still_writes_both(self):
        lowcoverage.write_files(self.genome, [])
        self.assertEqual(self.read("s_lowCoverage.bed"), "")
        self.assertEqual(self.read("s_genome_masked.fasta").split("\n", 1)[1].replace("\n", ""), self.seq)


class TheText(unittest.TestCase):

    def found(self, stretches, length=235645):
        return lowcoverage.LowCoverage(stretches, length, None)

    def test_the_summary_phrase(self):
        self.assertEqual(lowcoverage.summary_warnings(self.found([(100, 985, 4)])),
                         ["885 bases (0.4%) covered by fewer than 10 reads"])
        self.assertEqual(lowcoverage.summary_warnings(self.found([(0, 5000, 4), (6000, 6385, 1)])),
                         ["5,385 bases (2.3%) covered by fewer than 10 reads"])

    def test_one_base(self):
        self.assertEqual(lowcoverage.summary_warnings(self.found([(100, 101, 9)])),
                         ["1 base (under 0.1%) covered by fewer than 10 reads"])

    def test_the_log_names_the_files(self):
        self.assertEqual(lowcoverage.warning_lines(self.found([(100, 900, 4), (1000, 1085, 4)]), "s_genome.fasta"),
                         ["WARNING! 885 bases (0.4%) covered by fewer than 10 reads, in 2 stretches of s_genome.fasta "
                          "(listed in s_lowCoverage.bed; N in s_genome_masked.fasta)\n"])

    def test_nothing_thin_says_nothing(self):
        self.assertEqual(lowcoverage.summary_warnings(self.found([])), [])
        self.assertEqual(lowcoverage.warning_lines(self.found([]), "s_genome.fasta"), [])

    def test_not_checked(self):
        failed = lowcoverage.LowCoverage([], None, "bowtie2 exited 1")
        self.assertEqual(lowcoverage.summary_warnings(failed), ["low coverage not checked"])
        self.assertEqual(lowcoverage.warning_lines(failed, "s_genome.fasta"),
                         ["WARNING! The genome was not checked for low coverage: bowtie2 exited 1\n"])


COMPLEMENT = str.maketrans("ACGT", "TGCA")


@unittest.skipUnless(os.path.exists(os.path.join(REPO, "src", "condaCurrent", "bin", "bowtie2")), "needs the tools")
class WithTheRealTools(unittest.TestCase):
    """An 8 kb genome and 100-base read pairs 300 bases long, starting every 10 bases (up to 20 reads)."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="low297_")
        self.addCleanup(shutil.rmtree, self.dir)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.dir)
        rng = random.Random(297)
        self.seq = "".join(rng.choice("ACGT") for _ in range(8000))
        self.genome = os.path.join(self.dir, "s_genome.fasta")
        with open(self.genome, "w") as fh:
            fh.write(">finalScaffold_s\n%s\n" % self.seq)

    def reads(self, name, starts):
        paths = ["%s_%d.fastq" % (name, mate) for mate in (1, 2)]
        with open(paths[0], "w") as one, open(paths[1], "w") as two:
            for n, start in enumerate(starts):
                piece = self.seq[start:start + 300]
                for fh, read in ((one, piece[:100]), (two, piece[-100:].translate(COMPLEMENT)[::-1])):
                    fh.write("@r%d\n%s\n+\n%s\n" % (n, read, "I" * 100))
        return tuple(paths)

    def check(self, assembly, fill=None):
        runner = toolrunner.ToolRunner(REPO + "/")
        found = lowcoverage.check_low_coverage(self.genome, assembly, fill, "2", runner)
        self.assertIsNone(found.failure)
        self.assertEqual(found.length, 8000)
        self.assertFalse(os.path.exists(lowcoverage.WORK_FOLDER))
        return found.stretches

    FULL = range(0, 7701, 10)
    HOLED = [s for s in range(0, 7701, 10) if s + 300 <= 3000 or s >= 5000]   # nothing over 3,000-5,000

    def test_covered_throughout_lists_nothing(self):
        self.assertEqual(self.check(self.reads("a", self.FULL)), [])

    def test_a_hole_is_listed_unless_the_fill_reads_cover_it(self):
        holed = self.reads("a", self.HOLED)
        [(start, end, lowest)] = self.check(holed)
        self.assertTrue(2800 <= start <= 3000 and 5000 <= end <= 5200 and lowest == 0, (start, end, lowest))
        self.assertEqual(self.check(holed, self.reads("f", self.FULL)), [])
        self.assertEqual(self.check(holed, holed), [(start, end, 0)])   # the same reads again add nothing

    def test_duplicates_do_not_count(self):
        # one pair 50 times over the hole
        [(start, end, lowest)] = self.check(self.reads("a", self.HOLED + [4000] * 50))
        self.assertTrue(start <= 3000 and end >= 5000 and lowest == 0, (start, end, lowest))


class DeliveringRunner(test_pileupcap.FakeRunner):
    """Runs nothing, but bcftools writes the genome stage 6 delivers and `samtools depth` its depths, one
    list for each time it is asked."""

    def __init__(self, genome, *depths):
        super().__init__([5])
        self.genome, self.asked, self.aligned = genome, list(depths), []

    def run(self, tool, *args, stdout=None, **kwargs):
        super().run(tool, *args, stdout=stdout, **kwargs)
        if tool == "bcftools":
            with open(stdout, "w") as fh:
                fh.write(">finalScaffold_p\n%s\n" % self.genome)
        if tool == "bowtie2" and lowcoverage.WORK_FOLDER in args[args.index("-x") + 1]:
            self.aligned.append(args[args.index("-1") + 1])
        if tool == "samtools" and args[0] == "depth":
            if self.asked[0] is None:
                raise toolrunner.ToolError("samtools", ["samtools", "depth"], 1, "out of memory")
            with open(stdout, "w") as fh:
                fh.writelines("finalScaffold_p\t%d\t%d\n" % place for place in enumerate(self.asked.pop(0), 1))
        return ""


@unittest.skipUnless(assemblypipeline is not None, "assemblypipeline not importable")
class StageSix(unittest.TestCase):
    """The real stage with its tools faked."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="low297_")
        self.addCleanup(shutil.rmtree, self.dir)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.dir)
        os.makedirs("5_refineAssembly")
        os.makedirs("1_cleanReads")
        rng = random.Random(6)
        self.genome = "".join(rng.choice("ACGT") for _ in range(2000))
        with open("5_refineAssembly/finalScaffold.fasta", "w") as fh:
            fh.write(">finalScaffold\n" + self.genome)

    def stage6(self, *asked, fill=(None, None)):
        self.ctx = SimpleNamespace(stage=None, genome=None, warnings=[])
        self.runner = DeliveringRunner(self.genome, *asked)
        log = io.StringIO()
        s = SimpleNamespace(
            config=SimpleNamespace(second_consensus=True, read1_to_fill=fill[0], read2_to_fill=fill[1]), ctx=self.ctx,
            log=lambda *a: None, runner=self.runner, logFile=log, projectName="p",
            installationDirectory=REPO + "/", threads="1", batch_dir=self.dir)
        assemblypipeline._final_consensus(s)
        with open("p_genome.fasta") as fh:
            self.assertEqual(fh.read(), ">finalScaffold_p\n%s\n" % self.genome)   # whatever the check found
        return log.getvalue()

    def coverage_warnings(self):
        return [w for w in self.ctx.warnings if "reads" in w or "low coverage" in w]

    THIN = depths((30, 1000), (4, 50), (30, 950))

    def test_no_fill_reads(self):
        text = self.stage6(self.THIN)
        self.assertEqual(self.coverage_warnings(), ["50 bases (2.5%) covered by fewer than 10 reads"])
        self.assertIn("WARNING! 50 bases (2.5%) covered by fewer than 10 reads, in 1 stretch of p_genome.fasta", text)
        with open("p_lowCoverage.bed") as fh:
            self.assertEqual(fh.read(), "finalScaffold_p\t1000\t1050\t4\n")
        self.assertEqual(len(self.runner.aligned), 1)

    def test_fill_reads_are_aligned_only_if_something_is_thin(self):
        self.stage6([30] * 2000, fill=("/f_1.fastq", "/f_2.fastq"))
        self.assertEqual((self.coverage_warnings(), len(self.runner.aligned)), ([], 1))
        self.stage6(self.THIN, depths((0, 1000), (12, 50), (0, 950)), fill=("/f_1.fastq", "/f_2.fastq"))
        self.assertEqual((self.coverage_warnings(), self.runner.aligned[1:]), ([], ["/f_1.fastq"]))
        with open("p_lowCoverage.bed") as fh:
            self.assertEqual(fh.read(), "")

    def test_a_check_that_fails_completes_the_sample_and_leaves_no_earlier_files(self):
        self.stage6(self.THIN)
        self.assertTrue(os.path.exists("p_lowCoverage.bed") and os.path.exists("p_genome_masked.fasta"))
        text = self.stage6(None)
        self.assertEqual(self.coverage_warnings(), ["low coverage not checked"])
        self.assertIn("WARNING! The genome was not checked for low coverage: samtools exited 1\n", text)
        self.assertFalse(os.path.exists("p_lowCoverage.bed") or os.path.exists("p_genome_masked.fasta"))

    def test_depths_that_do_not_cover_the_genome_are_a_failure(self):
        self.stage6([30] * 1500)
        self.assertEqual(self.coverage_warnings(), ["low coverage not checked"])


if __name__ == "__main__":
    unittest.main()
