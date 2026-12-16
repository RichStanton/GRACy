"""SNP calling with the real tools on reads whose every pair is there three times (#340, the issue's
reproduction at a test's size).

"Perform deduplication: No" must keep every pair: fastuniq used to remove identical pairs whatever the
setting said, so No gave the same depth as Yes. With Yes, picard marks two of each three copies and lofreq
ignores them; the sample's log says how many, from picard's metrics. 8,000 `merlinVar` pairs, three
copies each, run twice: about half a minute.
"""

import gzip
import os
import re
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import toolrunner  # noqa: E402

READS = os.path.join(REPO, "testDataset", "reads")
GENOME = os.path.join(REPO, "data", "merlinReference", "hcmv_genome.fasta")
FIXTURES = os.path.join(REPO, "tests", "fixtures", "snpcalling")
PAIRS, COPIES = 8000, 3
RUNNER = toolrunner.ToolRunner(REPO + "/")
MISSING = [path for path in (RUNNER.argv(tool)[0] for tool in ("lofreq", "bowtie2", "trim_galore", "java"))
           if not os.path.exists(path)] + [path for path in (READS, GENOME) if not os.path.exists(path)]


def _triplicate(source, dest):
    """The first PAIRS records of `source`, each written COPIES times, the copies' names told apart."""
    with open(source) as src:
        records = [[next(src) for _ in range(4)] for _ in range(PAIRS)]
    with open(dest, "w") as dst:
        for copy in range(COPIES):
            for name, seq, plus, qual in records:
                head, _, mate = name.rstrip("\n").partition("/")
                dst.write("%s_c%d%s\n%s%s%s" % (head, copy, "/" + mate if mate else "", seq, plus, qual))


@unittest.skipIf(MISSING, "toolchain or test data not installed (no %s)" % ", ".join(MISSING))
class EveryPairThreeTimes(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        import snpcallingpipeline
        cls.dir = tempfile.mkdtemp(prefix="snpdups_")
        cls.addClassCleanup(shutil.rmtree, cls.dir)
        cls.addClassCleanup(os.environ.__setitem__, "PATH", os.environ.get("PATH", ""))
        pair = tuple(os.path.join(cls.dir, "trip_%d.fastq" % mate) for mate in (1, 2))
        for mate, path in zip((1, 2), pair):
            _triplicate(os.path.join(READS, "merlinVar_%d.fastq" % mate), path)
        files = {}
        for suffix in ("_annotation.gff", "_cds.fasta"):
            files[suffix] = os.path.join(cls.dir, "genome.fasta" + suffix)
            with gzip.open(os.path.join(FIXTURES, "merlin_reference.fasta" + suffix + ".gz")) as src, \
                    open(files[suffix], "wb") as dst:
                shutil.copyfileobj(src, dst)
        cls.logs = {}
        for deduplication in (True, False):
            out = os.path.join(cls.dir, "yes" if deduplication else "no")
            scratch = os.path.join(cls.dir, "scratch_" + os.path.basename(out))
            os.mkdir(scratch)
            settings = snpcallingpipeline.RunSettings(
                threads=4, base_quality=30, deduplication=deduplication, reference_fasta=GENOME,
                annotation_gff=files["_annotation.gff"], cds_fasta=files["_cds.fasta"], batch_dir=out,
                installation_directory=REPO + "/", scratch_dir=scratch)
            (result,) = snpcallingpipeline.call_snps_batch([pair], settings, log=lambda line: None)
            assert result.ok, "deduplication %s: failed in %s: %s" % (deduplication, result.stage, result.reason)
            with open(os.path.join(out, "trip_logFile.txt")) as fh:
                cls.logs[deduplication] = fh.read()

    def median(self, deduplication):
        return int(re.search(r"^median ([\d,]+) usable reads per base", self.logs[deduplication], re.M)
                   .group(1).replace(",", ""))

    def test_no_keeps_every_copy(self):
        ratio = self.median(False) / self.median(True)
        self.assertGreater(ratio, 2.5, "No's usable reads are only %.2f times Yes's" % ratio)
        self.assertLess(ratio, 3.5)

    def test_no_says_duplicates_were_kept(self):
        self.assertIn("\nduplicates: kept, none marked (Perform deduplication: No)\n", self.logs[False])

    def test_yes_says_how_many_picard_marked(self):
        found = re.search(r"^duplicates: ([\d,]+) of ([\d,]+) pairs \(([\d.]+)%\) marked and ignored$",
                          self.logs[True], re.M)
        self.assertIsNotNone(found, self.logs[True])
        marked, pairs = (int(found.group(n).replace(",", "")) for n in (1, 2))
        self.assertAlmostEqual(marked / pairs, (COPIES - 1) / COPIES, delta=0.03)
        self.assertEqual(float(found.group(3)), round(100 * marked / pairs, 1))


if __name__ == "__main__":
    unittest.main()
