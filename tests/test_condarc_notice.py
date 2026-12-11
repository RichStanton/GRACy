"""install.sh points out a user conda config that lists Anaconda's `defaults` channel (#226).

GRACy's installer before #193 ran `conda config --add channels bioconda`, which wrote the user's
~/.condarc with `bioconda` and `defaults` under `channels`, so every conda on the machine takes packages
from `defaults` (Anaconda's terms: a paid licence for organisations of 200+ people). GRACy no longer uses
it, but can't tell its lines from the user's, so it tells and never edits (decisions on #226):

- check_condarc.sh, against a fake HOME: any user-level conda config listing `defaults` under `channels`
  gets a notice naming the file and the line; a config without it, or none, is silent; the exit code is
  0 either way; every file is byte-identical afterwards.
- install.sh runs it on every run, with the user's real HOME.
"""

import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECK = os.path.join(REPO, "src", "scripts", "utils", "check_condarc.sh")

OLD_INSTALLER = "notify_outdated_conda: false\nchannels:\n  - bioconda\n  - defaults\n"


class Notice(unittest.TestCase):

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="condarc226_")
        self.addCleanup(shutil.rmtree, self.home)

    def write(self, rel, text):
        path = os.path.join(self.home, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def snapshot(self):
        files = {}
        for root, _dirs, names in os.walk(self.home):
            for name in names:
                path = os.path.join(root, name)
                with open(path, "rb") as fh:
                    files[path] = hashlib.sha256(fh.read()).hexdigest()
        return files

    def run_check(self):
        env = {k: v for k, v in os.environ.items() if k not in ("XDG_CONFIG_HOME", "CONDARC")}
        env["HOME"] = self.home
        before = self.snapshot()
        proc = subprocess.run(["bash", CHECK], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              universal_newlines=True, env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(self.snapshot(), before, "the check changed a file")
        return proc.stdout

    def test_the_old_installers_file_gets_the_notice(self):
        path = self.write(".condarc", OLD_INSTALLER)
        out = self.run_check()
        self.assertIn(path, out)
        self.assertIn("line 4: - defaults", out)
        for words in ("before December 2026", "Anaconda", "paid licence for organisations of 200+ people",
                      "GRACy doesn't use it", "conda config --remove channels defaults"):
            self.assertIn(words, out)

    def test_an_edited_file_is_just_as_exposed(self):
        path = self.write(".conda/condarc", "channels:\n  - conda-forge\n  - defaults\nalways_yes: true\n")
        self.assertIn(path, self.run_check())

    def test_the_xdg_location_and_an_inline_list(self):
        path = self.write(".config/conda/condarc", "channels: [bioconda, defaults]\n")
        out = self.run_check()
        self.assertIn(path, out)
        self.assertIn("line 1", out)

    def test_a_config_without_defaults_is_silent(self):
        self.write(".condarc", "channels:\n  - conda-forge\n  - bioconda\ndefault_channels:\n  - defaults\n")
        self.assertEqual(self.run_check(), "")

    def test_defaults_outside_channels_is_silent(self):
        self.write(".condarc", "channels:\n  - conda-forge\ncustom_channels:\n  defaults: https://example.org\n")
        self.assertEqual(self.run_check(), "")

    def test_no_config_is_silent(self):
        self.assertEqual(self.run_check(), "")


class InstallShRunsIt(unittest.TestCase):

    def test_on_every_run_with_the_users_home(self):
        with open(os.path.join(REPO, "install.sh")) as fh:
            lines = [line.strip() for line in fh]
        self.assertIn("bash ./src/scripts/utils/check_condarc.sh", lines)
        # After the envs are installed (its scratch HOME is gone by then), not inside a conda call.
        self.assertGreater(lines.index("bash ./src/scripts/utils/check_condarc.sh"), lines.index('rm -rf "$condaHome"'))


if __name__ == "__main__":
    unittest.main()
