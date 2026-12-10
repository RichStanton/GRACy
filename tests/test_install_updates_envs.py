"""Re-running install.sh brings an existing env up to its lock (#195).

From #195 on, each env step changes an env that's already installed (bwa joins the current env), so
"already installed" can't mean "leave it". install.sh keeps a copy of the lock it installed from in
the env (`.gracy-env.lock`); an env whose copy differs from envs/<env>.lock (or has none) is updated
from the lock (`conda install --file`, the exact builds, nothing solved), and a missing env is
created. Runs the real install.sh in a scratch tree with a conda that only records its calls.
"""

import os
import shutil
import stat
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENVS = {"app": ("condaApp", "python"), "current": ("condaCurrent", "samtools"),
        "tools": ("condaTools", "bedtools"), "spades": ("condaSpades", "spades.py"), "legacy": ("condaLegacy", "ragout"),
        "lofreq": ("condaLofreq", "lofreq")}

FAKE_CONDA = r"""#!/bin/bash
echo "$*" >> "%(log)s"
# create/install -p <prefix> --file <lock>: make the env's check binary, as a real install would
prefix=""; while [ $# -gt 0 ]; do [ "$1" = -p ] && prefix=$2; shift; done
[ -n "$prefix" ] && mkdir -p "$prefix/bin" && for b in python samtools bedtools spades.py ragout lofreq; do
  touch "$prefix/bin/$b"; chmod +x "$prefix/bin/$b"; done
exit 0
"""


class InstallBringsEachEnvToItsLock(unittest.TestCase):

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="install_envs_")
        self.addCleanup(shutil.rmtree, self.root)
        for rel in ("install.sh", "src/.GRACy_main.py", "src/scripts/utils/check_install_path.sh"):
            os.makedirs(os.path.dirname(os.path.join(self.root, rel)), exist_ok=True)
            shutil.copy(os.path.join(REPO, rel), os.path.join(self.root, rel))
        os.makedirs(os.path.join(self.root, "envs"))
        for env in ENVS:
            self.write("envs/%s.lock" % env, "@EXPLICIT\nhttps://conda.anaconda.org/conda-forge/%s-1.0-0.conda\n" % env)
        self.log = os.path.join(self.root, "conda_calls.txt")
        conda = self.write("src/miniforge/bin/conda", FAKE_CONDA % {"log": self.log})
        os.chmod(conda, os.stat(conda).st_mode | stat.S_IXUSR)

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def installed(self, env, lock_copy):
        folder, check = ENVS[env]
        binary = self.write("src/%s/bin/%s" % (folder, check), "")
        os.chmod(binary, os.stat(binary).st_mode | stat.S_IXUSR)
        if lock_copy is not None:
            self.write("src/%s/.gracy-env.lock" % folder, lock_copy)

    def install(self):
        out = subprocess.run(["bash", "install.sh"], cwd=self.root, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, universal_newlines=True, timeout=120)
        calls = open(self.log).read().splitlines() if os.path.exists(self.log) else []
        return out.stdout, calls

    def lock(self, env):
        with open(os.path.join(self.root, "envs", env + ".lock")) as fh:
            return fh.read()

    def calls_for(self, calls, folder):
        return [c for c in calls if "./src/%s " % folder in c + " "]

    def test_an_env_at_its_lock_is_left_alone(self):
        for env in ENVS:
            self.installed(env, self.lock(env))
        out, calls = self.install()
        self.assertEqual(calls, [], out)
        self.assertIn("condaCurrent env up to date", out)

    def test_an_env_whose_lock_changed_is_updated_from_it(self):
        for env in ENVS:
            self.installed(env, self.lock(env))
        self.installed("current", "@EXPLICIT\nhttps://conda.anaconda.org/conda-forge/current-0.9-0.conda\n")
        out, calls = self.install()
        (call,) = self.calls_for(calls, "condaCurrent")
        self.assertRegex(call, r"^install .*-p \./src/condaCurrent .*--file \./envs/current\.lock")
        self.assertEqual(len(calls), 1, calls)
        self.assertIn("condaCurrent env updated", out)
        with open(os.path.join(self.root, "src", "condaCurrent", ".gracy-env.lock")) as fh:
            self.assertEqual(fh.read(), self.lock("current"))

    def test_an_env_installed_before_the_copy_existed_is_updated(self):
        for env in ENVS:
            self.installed(env, self.lock(env))
        self.installed("tools", None)
        os.remove(os.path.join(self.root, "src", "condaTools", ".gracy-env.lock"))
        out, calls = self.install()
        self.assertEqual(len(self.calls_for(calls, "condaTools")), 1, calls)
        self.assertTrue(self.calls_for(calls, "condaTools")[0].startswith("install "))

    def test_a_missing_env_is_created_and_remembers_its_lock(self):
        for env in ENVS:
            if env != "current":
                self.installed(env, self.lock(env))
        out, calls = self.install()
        (call,) = self.calls_for(calls, "condaCurrent")
        self.assertRegex(call, r"^create .*-p \./src/condaCurrent .*--file \./envs/current\.lock")
        with open(os.path.join(self.root, "src", "condaCurrent", ".gracy-env.lock")) as fh:
            self.assertEqual(fh.read(), self.lock("current"))

    def test_a_failed_update_keeps_the_old_copy(self):
        for env in ENVS:
            self.installed(env, self.lock(env))
        self.installed("current", "old\n")
        conda = os.path.join(self.root, "src", "miniforge", "bin", "conda")
        with open(conda, "a") as fh:
            fh.write("")
        with open(conda) as fh:
            text = fh.read().replace("exit 0", "exit 1")
        with open(conda, "w") as fh:
            fh.write(text)
        out, _calls = self.install()
        with open(os.path.join(self.root, "src", "condaCurrent", ".gracy-env.lock")) as fh:
            self.assertEqual(fh.read(), "old\n")   # so the next run tries again
        self.assertIn("condaCurrent env was not updated", out)


if __name__ == "__main__":
    unittest.main()
