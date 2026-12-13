"""The real tools, with each character in their folder's path: keeps pathcheck's lists true (#284).

If a tool upgrade makes one of these fail, change the list in src/scripts/utils/pathcheck.py and the
manual (chapters 3 and 10): a refused character that now works needn't be refused, and one that stopped
working must be. SPAdes runs on a few thousand simulated reads; everything here takes about a minute.
"""

import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import assemblyconf  # noqa: E402
import pathcheck  # noqa: E402
import qualityfilter  # noqa: E402
import toolrunner  # noqa: E402
from toolpath import ensure_tool_path  # noqa: E402

RUNNER = toolrunner.ToolRunner(REPO + "/")
MISSING = [path for path in (RUNNER.argv(tool)[0] for tool in ("spades.py", "makeblastdb", "blastn", "prinseq-lite.pl"))
           if not os.path.exists(path)]
# Every character a name can hold that isn't a letter or digit, and samples of whitespace and non-ASCII.
CHARACTERS = [chr(n) for n in range(32, 127) if not chr(n).isalnum() and chr(n) != "/"] + ["\t", "\n", "é", "中"]


def simulated_reads(folder, pairs=3000, size=8000):
    """A genome of `size` bases (returned) and `pairs` error-prone 150-base read pairs from it, as
    r1.fq and r2.fq in `folder`."""
    rand = random.Random(1)
    genome = "".join(rand.choice("ACGT") for _ in range(size))

    def reverse(seq):
        return seq[::-1].translate(str.maketrans("ACGT", "TGCA"))

    def record(name, seq):
        bases, quality = list(seq), [rand.choice("FGHI") for _ in seq]
        for i in range(len(bases)):
            if rand.random() < 0.005:
                bases[i], quality[i] = rand.choice("ACGT"), "#"
        return "@%s\n%s\n+\n%s\n" % (name, "".join(bases), "".join(quality))

    with open(os.path.join(folder, "r1.fq"), "w") as one, open(os.path.join(folder, "r2.fq"), "w") as two:
        for n in range(pairs):
            length = max(260, int(rand.gauss(400, 40)))
            start = rand.randrange(0, size - length)
            fragment = genome[start:start + length]
            if rand.random() < 0.5:
                fragment = reverse(fragment)
            one.write(record("r%d/1" % n, fragment[:150]))
            two.write(record("r%d/2" % n, reverse(fragment)[:150]))
    return genome


@unittest.skipIf(MISSING, "toolchain not installed (no %s)" % ", ".join(MISSING))
class RealTools(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="pathchars_")
        cls.addClassCleanup(shutil.rmtree, cls.dir)
        cls.addClassCleanup(os.environ.__setitem__, "PATH", os.environ.get("PATH", ""))
        ensure_tool_path(REPO + "/")
        cls.source = os.path.join(cls.dir, "source")
        os.mkdir(cls.source)
        genome = simulated_reads(cls.source)
        for name, text in (("g.fasta", ">g\n%s\n" % genome), ("q.fasta", ">q\n%s\n" % genome[500:900])):
            with open(os.path.join(cls.source, name), "w") as fh:
                fh.write(text)

    def tool(self, folder, tool, *args):
        return subprocess.run(RUNNER.argv(tool) + list(args), cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def folder(self, name):
        """A new folder called `name`, with the reads and genome in it, in a new folder of its own."""
        path = os.path.join(tempfile.mkdtemp(dir=self.dir), name)
        shutil.copytree(self.source, path)
        return path

    def blast_works(self, folder):
        made = self.tool(folder, "makeblastdb", "-dbtype", "nucl", "-in", "g.fasta")
        found = self.tool(folder, "blastn", "-query", "q.fasta", "-db", "g.fasta", "-outfmt", "6")
        return made.returncode == 0 and found.returncode == 0 and found.stdout.startswith(b"q\tg\t")

    def spades_works(self, folder):
        # with getBestAssembly.py's arguments: --careful is what runs shell commands in the folder
        done = self.tool(folder, "spades.py", "-t", "2", "-m", "4", "-1", "r1.fq", "-2", "r2.fq", "--cov-cutoff", "auto",
                         "--careful", "-k", "53,63,73,83", "-o", "o")
        return done.returncode == 0 and os.path.isfile(os.path.join(folder, "o", "scaffolds.fasta"))


class TheLists(RealTools):

    def test_annotations_list_is_what_blast_cant_handle(self):
        fails = [c for c in CHARACTERS if not self.blast_works(self.folder("x%sy" % c))]
        self.assertEqual(fails, [c for c in CHARACTERS if pathcheck.ANNOTATION.refuses(c)])

    def test_assemblys_list_is_what_spades_or_blast_cant_handle(self):
        refused = [c for c in CHARACTERS if pathcheck.ASSEMBLY.refuses(c)]
        allowed = "x" + "".join(c for c in CHARACTERS if c not in refused) + "y"
        folder = self.folder(allowed)
        self.assertTrue(self.blast_works(folder), "BLAST fails in a folder called %r" % allowed)
        self.assertTrue(self.spades_works(folder), "SPAdes fails in a folder called %r" % allowed)

        def works(character):
            path = self.folder("x%sy" % character)
            if character in "*?":   # they fail beside a folder they match, with the same files in it
                shutil.copytree(folder, os.path.join(os.path.dirname(path), "xzy"))
            return self.blast_works(path) and self.spades_works(path)
        with ThreadPoolExecutor(max(2, (os.cpu_count() or 2) // 2)) as pool:
            still_work = [c for c, ok in zip(refused, pool.map(works, refused)) if ok]
        self.assertEqual(still_work, [], "refused, but the tools can handle them")


class PrinseqThroughLinks(RealTools):

    def test_reads_called_anything(self):
        """Stage 1 on reads whose own path prinseq can't open, through the pipeline's links."""
        import assemblypipeline   # Biopython: the app env
        reads = os.path.join(self.dir, "Smith & Jones (it's 2026); a,b")
        shutil.copytree(self.source, reads)
        sample = os.path.join(self.dir, "S1")
        os.mkdir(sample)
        config = assemblyconf.AssemblyConfig(
            project_name="S1", read1=os.path.join(reads, "r1.fq"), read2=os.path.join(reads, "r2.fq"),
            quality_filter=True, denovo_assembly=False, scaffolding=False, first_consensus=False, refine_assembly=False,
            second_consensus=False, min_qual_mean=28, trim_left=7, min_len=50)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(sample)
        quiet = type("QuietLog", (), {"record": lambda self, *a, **k: None})()
        runner = toolrunner.ToolRunner(REPO + "/", log=quiet)
        with self.assertRaises(toolrunner.ToolError):   # why the links are needed
            qualityfilter.quality_filter(config, config.read1, config.read2, "S1", runner)
        with open(os.path.join(sample, "log"), "w") as log:
            linked = assemblypipeline._link_reads(config, sample, log)
        qualityfilter.quality_filter(linked, linked.read1, linked.read2, "S1", runner)
        for mate in "12":
            with open("S1_hq_%s.fastq" % mate) as fh:
                self.assertGreater(sum(1 for _ in fh), 4 * 2000)


if __name__ == "__main__":
    unittest.main()
