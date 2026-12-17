"""GapFiller runs the bwa it is given (-B), never one it finds itself (#195).

It used to build `<install>/src/conda…/bin/bwa` from -q, so moving bwa into the current env would have
left GapFiller silently on the old copy. GRACy's sites pass `-B` from the command runner's table.
"""

import os
import re
import stat
import subprocess
import sys
import tempfile
import shutil
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAPFILLER = os.path.join(REPO, "src", "scripts", "assembly", "utils", "GapFiller")
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import toolrunner  # noqa: E402

PERL = toolrunner.ToolRunner(REPO + "/").argv("perl")[0]


@unittest.skipUnless(os.path.exists(PERL), "toolchain not installed (no %s)" % PERL)
class GapFillerRunsTheBwaItIsGiven(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="gapfiller_bwa_")
        self.addCleanup(shutil.rmtree, self.dir)
        self.write("scaf.fa", ">s1\n" + "ACGT" * 5 + "N" * 10 + "ACGT" * 5 + "\n")
        for name in ("r_1.fq", "r_2.fq"):
            self.write(name, "@r1\n" + "ACGT" * 5 + "\n+\n" + "I" * 20 + "\n")
        self.write("lib.txt", "lib1 bwa r_1.fq r_2.fq 300 0.25 FR\n")
        self.calls = os.path.join(self.dir, "calls.txt")
        self.bwa = self.write("fakebwa", '#!/bin/sh\necho "$@" >> %s\nexit 1\n' % self.calls)
        os.chmod(self.bwa, os.stat(self.bwa).st_mode | stat.S_IXUSR)

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def gapfiller(self, *args):
        return subprocess.run([PERL, GAPFILLER, "-l", "lib.txt", "-s", "scaf.fa", "-b", "out", *args], cwd=self.dir,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, timeout=120)

    def test_it_indexes_with_the_given_bwa(self):
        self.gapfiller("-B", self.bwa)
        with open(self.calls) as fh:
            self.assertRegex(fh.readline(), r"^index -a \w+ \S+ -p ")   # its working copy of the scaffolds

    def test_without_B_it_refuses_before_mapping(self):
        out = self.gapfiller()
        self.assertNotEqual(out.returncode, 0, out.stdout)
        self.assertIn("Parameter -B is required", out.stdout)
        self.assertNotIn("Mapping reads", out.stdout)

    def test_it_no_longer_takes_an_installation_directory(self):
        with open(GAPFILLER) as fh:
            text = fh.read()
        self.assertNotIn("installationDirectory", text)


class GracyPassesBwaFromTheRunner(unittest.TestCase):

    def test_every_gapfiller_call_passes_B_from_runner_argv(self):
        sites = 0
        for root, _dirs, files in os.walk(os.path.join(REPO, "src", "scripts")):
            for name in files:
                if name.endswith(".py"):
                    with open(os.path.join(root, name)) as fh:
                        for line in fh:
                            if re.search(r'runner\.run\("perl",[^\n]*GapFiller"', line):
                                sites += 1
                                with self.subTest(file=name, line=line.strip()[:80]):
                                    self.assertIn('"-B", runner.argv("bwa")[0]', line)
                                    self.assertNotIn('"-q"', line)
        self.assertEqual(sites, 1)   # assemblypipeline.gap_fill (stages 3 and 6, #383); the centre scaffold's run went in #391


if __name__ == "__main__":
    unittest.main()
