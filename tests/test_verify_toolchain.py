"""tests/harness/verify_toolchain.sh checks tools where the pipeline runs them, and a missing
script is MISSING-BIN, never "ok" (#65).

- SPAdes runs from its own env, src/condaSpades (ADR-0002, toolrunner.TOOLS), but the script checked
  src/conda: spades-core was a false MISSING-BIN.
- spades.py was a false "ok": run() only checked the command's FIRST word, here the base env's python,
  and python's "can't open file" exit (2) counted as "loaded". Every interpreter-run check
  (bowtie2-build, trim_galore, prinseq, interleave, normalize, ragout) had the same hole.

Runs the real script in a throwaway install tree with fake tools. No deps (bash).
"""

import os
import shutil
import stat
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(REPO, "tests", "harness", "verify_toolchain.sh")

# An interpreter that, like python/perl, fails with exit 2 when its script is missing.
INTERPRETER = '#!/bin/sh\n[ -f "$1" ] || { echo "can\'t open file \'$1\': [Errno 2] No such file or directory" >&2; exit 2; }\nexit 0\n'


class VerifyToolchain(unittest.TestCase):

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="verify_toolchain_")
        self.addCleanup(shutil.rmtree, self.root)
        os.makedirs(os.path.join(self.root, "tests", "harness"))
        shutil.copy(SCRIPT, os.path.join(self.root, "tests", "harness"))
        for env in ("condaApp", "condaCurrent", "condaTools", "condaLegacy", "condaSpades", "condaLofreq"):   # #193, #194, #198
            for interp in ("python", "perl"):
                self.tool(env, interp, INTERPRETER)

    def tool(self, env, name, text="#!/bin/sh\nexit 0\n"):
        d = os.path.join(self.root, "src", env, "bin")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, name)
        with open(path, "w") as fh:
            fh.write(text)
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)

    def results(self):
        out = subprocess.run(["bash", os.path.join(self.root, "tests", "harness", "verify_toolchain.sh")],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True).stdout
        found = {}
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 3 and parts[0] in ("app", "current", "tools", "legacy", "spades"):
                found[(parts[0], parts[1])] = parts[2].rstrip(":")   # "MISSING-BIN: <path>"
        return found, out

    def test_spades_is_checked_in_its_own_env(self):
        self.tool("condaSpades", "spades.py")
        self.tool("condaSpades", "spades-core")
        found, out = self.results()
        self.assertEqual(found.get(("spades", "spades.py")), "ok", out)
        self.assertEqual(found.get(("spades", "spades-core")), "ok", out)
        self.assertFalse([k for k in found if k[0] == "tools" and "spades" in k[1]], out)

    def test_missing_spades_is_missing_bin(self):
        found, out = self.results()
        self.assertEqual(found.get(("spades", "spades.py")), "MISSING-BIN", out)
        self.assertEqual(found.get(("spades", "spades-core")), "MISSING-BIN", out)

    def test_missing_script_run_by_an_interpreter_is_missing_bin(self):
        # The interpreters exist; the scripts don't.
        found, out = self.results()
        for key in (("current", "interleave"), ("current", "prinseq"), ("current", "bowtie2-build"),
                    ("current", "trim_galore"),   # #200
                    ("legacy", "ragout")):
            self.assertEqual(found.get(key), "MISSING-BIN", (key, out))

    def test_present_script_run_by_an_interpreter_is_ok(self):
        self.tool("condaCurrent", "interleave-reads.py")   # khmer's, in current since #200
        found, out = self.results()
        self.assertEqual(found.get(("current", "interleave")), "ok", out)

    def test_the_app_envs_python_and_libraries_are_checked(self):
        # #193: GRACy's own Python is the app env's; it must load PyQt5, Biopython, matplotlib,
        # numpy and Pillow. The fake python here just exits 0 (the libraries "load").
        found, out = self.results()
        self.assertEqual(found.get(("app", "python")), "ok", out)
        for library in ("PyQt5", "Bio", "matplotlib", "numpy", "PIL"):
            self.assertIn(library, open(SCRIPT).read())

    def test_a_missing_app_env_is_missing_bin(self):
        os.remove(os.path.join(self.root, "src", "condaApp", "bin", "python"))
        found, out = self.results()
        self.assertEqual(found.get(("app", "python")), "MISSING-BIN", out)

    def test_the_current_envs_tools_are_checked_there(self):
        # samtools 1.25 (#194), bwa 0.7.19 and bowtie2 2.5.5 (#195) moved into condaCurrent and out
        # of condaTools; bowtie2-build is run by the current env's python.
        for tool in ("samtools", "bwa", "bowtie2", "bowtie2-build"):
            self.tool("condaCurrent", tool)
        found, out = self.results()
        for tool in ("samtools", "bwa", "bowtie2", "bowtie2-build"):
            with self.subTest(tool=tool):
                self.assertEqual(found.get(("current", tool)), "ok", out)
                self.assertNotIn(("tools", tool), found, out)

    def test_summary_no_longer_lists_fixed_issues_as_known_failures(self):
        text = open(SCRIPT).read()
        self.assertNotIn("#30", text.split("SUMMARY", 1)[1])
        self.assertNotIn("segfault (#30)", text)


if __name__ == "__main__":
    unittest.main()
