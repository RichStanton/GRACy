"""Regression test: SPAdes runs from its own env, not the segfaulting pinned 3.12 (ADR-0002).

Background: the pinned `spades=3.12` (2018) segfaults on modern glibc (#30), which blocked the
#11 smoke test. The fix upgrades to SPAdes 4.x installed in a dedicated env (`src/condaSpades`)
so the py37 base env is left intact (ADR-0002). Guards:

  * text guards (always run): install.sh creates the condaSpades env with spades 4.x and does NOT
    install spades=3.12 into the base env; the two call sites invoke src/condaSpades
    (directly, or via the #12 command runner, whose table maps spades.py there).
  * runtime guard (skips without the env): src/condaSpades/bin/spades.py actually runs here.
"""
import os
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALL_SH = os.path.join(REPO, "install.sh")
SPADES_PY = os.path.join(REPO, "src", "condaSpades", "bin", "spades.py")
CALL_SITES = [
    os.path.join(REPO, "src", "scripts", "assembly", "utils", "getBestAssembly.py"),
    os.path.join(REPO, "src", "scripts", "assembly", "utils", "createCenterScaffold.py"),
]


class InstallCreatesDedicatedEnv(unittest.TestCase):
    def setUp(self):
        with open(INSTALL_SH) as fh:
            self.text = fh.read()

    def test_creates_condaspades_env_with_spades4(self):
        # Since #193 each env is created from its lock (envs/spades.lock -> src/condaSpades).
        self.assertIn("spades:condaSpades", self.text, "install.sh must create the dedicated src/condaSpades env")
        with open(os.path.join(REPO, "envs", "spades.lock")) as fh:
            self.assertRegex(fh.read(), r"/spades-4\.", "the spades env must hold SPAdes 4.x")

    def test_no_spades_in_the_tools_env(self):
        # The segfaulting 3.12 build must never come back with the tools (#30).
        with open(os.path.join(REPO, "envs", "tools.lock")) as fh:
            self.assertNotIn("/spades-", fh.read())


class CallSitesUseDedicatedEnv(unittest.TestCase):
    def test_call_sites_invoke_condaspades(self):
        # A call site either names the path directly or (since #12) goes through the command
        # runner as `run("spades.py", ...)`, whose table must then map it to src/condaSpades.
        for path in CALL_SITES:
            with open(path) as fh:
                text = fh.read()
            via_runner = 'run("spades.py"' in text
            self.assertTrue("src/condaSpades/bin/spades.py" in text or via_runner,
                            "%s must call SPAdes from src/condaSpades" % os.path.basename(path))
            self.assertNotIn("src/conda/bin/spades.py", text,
                             "%s still calls the base-env spades.py" % os.path.basename(path))

    def test_runner_table_maps_spades_to_its_dedicated_env(self):
        import sys
        sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
        import toolrunner
        self.assertEqual(toolrunner.ToolRunner("/g/").argv("spades.py"),
                         ["/g/src/condaSpades/bin/python", "/g/src/condaSpades/bin/spades.py"])


class SpadesActuallyRuns(unittest.TestCase):
    @unittest.skipUnless(os.path.exists(SPADES_PY), "src/condaSpades not installed")
    def test_spades_version_runs(self):
        py = os.path.join(REPO, "src", "condaSpades", "bin", "python")
        result = subprocess.run([py, SPADES_PY, "--version"],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out = result.stdout.decode(errors="replace")
        self.assertEqual(result.returncode, 0, "spades.py --version failed:\n%s" % out)
        self.assertIn("v4", out, "expected SPAdes 4.x, got: %s" % out.strip())


if __name__ == "__main__":
    unittest.main()
