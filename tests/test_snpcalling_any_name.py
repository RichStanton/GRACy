"""SNP calling with the real tools, on inputs and folders called anything (#341, as #284 did for assembly
and annotation).

Only the delivered results carry the sample's name; inside the sample's temp folder the tools see plain
names, so a read file, a genome or a folder named with spaces, brackets, `&`, quotes or accents works. The
output folder's name holds every character `test_path_characters.py` tries. 20,000 read pairs of
`merlinVar` against the Merlin genome: about half a minute.
"""

import gzip
import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import toolrunner  # noqa: E402
from test_path_characters import CHARACTERS  # noqa: E402

READS = os.path.join(REPO, "testDataset", "reads")
GENOME = os.path.join(REPO, "data", "merlinReference", "hcmv_genome.fasta")
FIXTURES = os.path.join(REPO, "tests", "fixtures", "snpcalling")
PAIRS = 20000
RUNNER = toolrunner.ToolRunner(REPO + "/")
MISSING = [path for path in (RUNNER.argv(tool)[0] for tool in ("lofreq", "bowtie2", "trim_galore", "java"))
           if not os.path.exists(path)] + [path for path in (READS, GENOME) if not os.path.exists(path)]

SAMPLE = "s 1 (x)&[y]é"
GENOME_NAME = "g h(1)&'[é].fasta"


def _head(source, dest, records):
    with open(source) as src, open(dest, "w") as dst:
        for n, line in enumerate(src):
            if n == 4 * records:
                break
            dst.write(line)


@unittest.skipIf(MISSING, "toolchain or test data not installed (no %s)" % ", ".join(MISSING))
class AnyName(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        import snpcallingpipeline
        cls.dir = tempfile.mkdtemp(prefix="snpnames_")
        cls.addClassCleanup(shutil.rmtree, cls.dir)
        cls.addClassCleanup(os.environ.__setitem__, "PATH", os.environ.get("PATH", ""))
        reads = os.path.join(cls.dir, "a b (1)é")
        os.mkdir(reads)
        cls.pair = tuple(os.path.join(reads, "%s_%d.fastq" % (SAMPLE, mate)) for mate in (1, 2))
        for mate, path in zip((1, 2), cls.pair):
            _head(os.path.join(READS, "merlinVar_%d.fastq" % mate), path, PAIRS)
        genomes = os.path.join(cls.dir, "d e (1)é")
        os.mkdir(genomes)
        cls.genome = os.path.join(genomes, GENOME_NAME)
        shutil.copyfile(GENOME, cls.genome)
        files = {}
        for suffix in ("_annotation.gff", "_cds.fasta"):
            files[suffix] = cls.genome + suffix
            with gzip.open(os.path.join(FIXTURES, "merlin_reference.fasta" + suffix + ".gz")) as src, \
                    open(files[suffix], "wb") as dst:
                shutil.copyfileobj(src, dst)
        cls.out = os.path.join(cls.dir, "x" + "".join(CHARACTERS) + "y")
        cls.start = os.path.join(cls.dir, "start")   # the scratch folder: the batch's, emptied by it
        os.mkdir(cls.start)
        settings = snpcallingpipeline.RunSettings(
            threads=4, base_quality=30, deduplication=True, reference_fasta=cls.genome,
            annotation_gff=files["_annotation.gff"], cds_fasta=files["_cds.fasta"], batch_dir=cls.out,
            installation_directory=REPO + "/", scratch_dir=cls.start)
        cls.results = snpcallingpipeline.call_snps_batch([cls.pair], settings, log=lambda line: None)

    def test_the_sample_completes(self):
        (result,) = self.results
        self.assertTrue(result.ok, "failed in %s: %s" % (result.stage, result.reason))
        self.assertEqual(result.name, SAMPLE)

    def test_its_results_are_named_after_it(self):
        self.assertEqual(sorted(os.listdir(self.out)), sorted(
            [SAMPLE + suffix for suffix in ("_SNPs.vcf", "_SNPs.vcf_snpEffect.txt", "_SNPs.vcf_snpFreq.txt",
                                            "_alignment_sorted.bam", "_alignment_sorted.bam.bai", "_snpTable.txt",
                                            "_logFile.txt", "_tools.log")] + ["batch_summary.txt"]))

    def test_snps_are_found(self):
        with open(os.path.join(self.out, SAMPLE + "_SNPs.vcf")) as fh:
            calls = [line for line in fh if not line.startswith("#")]
        self.assertGreater(len(calls), 1000)

    def test_the_snp_tables_column_is_the_sample(self):
        with open(os.path.join(self.out, SAMPLE + "_snpTable.txt")) as fh:
            self.assertEqual(fh.readline().rstrip("\t\n").split("\t")[-1], SAMPLE)

    def test_the_vcf_names_the_users_genome(self):
        with open(os.path.join(self.out, SAMPLE + "_SNPs.vcf")) as fh:
            header = [line for line in fh if line.startswith("##")]
        self.assertIn("##reference=%s\n" % self.genome, header)
        (source,) = [line for line in header if line.startswith("##source=")]
        self.assertIn(" -f %s " % self.genome, source)

    def test_nothing_is_left_in_the_scratch_folder(self):
        self.assertEqual(os.listdir(self.start), [])


if __name__ == "__main__":
    unittest.main()
