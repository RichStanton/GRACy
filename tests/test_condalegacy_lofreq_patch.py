"""#17 / ADR-0005: lofreq's call-parallel wrapper keeps its Python 2 behaviour under Python 3.

Why this exists
---------------
lofreq 2.1.3.1's `call-parallel` is a Python script (lofreq2_call_pparallel.py). Moving lofreq from
the Python 2 env to condaLegacy (Python 3.6) changed one division at its region-splitting stop
condition (`total_length/(BIN_PER_THREAD*num_threads)`): Python 2 floored it, Python 3 doesn't. That
split the genome differently and moved its SNV quality threshold (48 -> 51 on merlinVar data). The
maintainer chose to restore Python 2 behaviour with a one-character patch applied at install time by
src/scripts/utils/patch_condalegacy.sh (verified: threshold 48, records identical to the old env).
"""

import os
import shutil
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATCHER = os.path.join(REPO, "src", "scripts", "utils", "patch_condalegacy.sh")
INSTALLED = os.path.join(REPO, "src", "condaLegacy", "bin", "lofreq2_call_pparallel.py")
UNPATCHED = "total_length/(BIN_PER_THREAD*num_threads)"
PATCHED = "total_length//(BIN_PER_THREAD*num_threads)"


class Patcher(unittest.TestCase):

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="patch_legacy_")
        self.addCleanup(shutil.rmtree, self.root)
        self.bin = os.path.join(self.root, "src", "condaLegacy", "bin")
        os.makedirs(self.bin)
        self.script = os.path.join(self.bin, "lofreq2_call_pparallel.py")

    def write(self, text):
        with open(self.script, "w") as fh:
            fh.write(text)

    def patch(self):
        return subprocess.run(["bash", PATCHER, self.root], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True)

    def test_restores_floor_division_at_both_sites_and_is_idempotent(self):
        self.write('LOG.debug("%%f" %% (x, %s))\nif biggest_length < %s:\n' % (UNPATCHED, UNPATCHED))
        for _ in range(2):                                  # second run must change nothing
            proc = self.patch()
            self.assertEqual(proc.returncode, 0, proc.stdout)
            text = open(self.script).read()
            self.assertEqual(text.count(PATCHED), 2)
            self.assertNotIn(UNPATCHED, text)

    def test_fails_loudly_if_the_expected_code_is_not_there(self):
        # e.g. a different lofreq version: never silently leave it unpatched
        self.write("def main():\n    pass\n")
        proc = self.patch()
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("lofreq", proc.stdout)


class InstallRunsThePatcher(unittest.TestCase):

    def test_install_sh_runs_it_for_fresh_and_existing_installs(self):
        text = open(os.path.join(REPO, "install.sh")).read()
        self.assertIn("patch_condalegacy.sh", text)
        # it must not sit inside the "already installed" skip, or existing installs never get it
        # after the loop that creates (or skips) every env, condaLegacy among them (#193)
        self.assertGreater(text.index("patch_condalegacy.sh"), text.index("legacy:condaLegacy"))
        # and after an update too (#195): updating condaLegacy from its lock reinstalls the unpatched wrapper
        self.assertGreater(text.index("patch_condalegacy.sh"), text.index('echo "$folder env up to date"'))
        self.assertGreater(text.index("patch_condalegacy.sh"), text.index('echo "$folder env updated"'))

    @unittest.skipUnless(os.path.exists(INSTALLED), "src/condaLegacy not installed")
    def test_the_installed_wrapper_is_patched(self):
        text = open(INSTALLED).read()
        self.assertNotIn(UNPATCHED, text)
        self.assertEqual(text.count(PATCHED), 2)


if __name__ == "__main__":
    unittest.main()
