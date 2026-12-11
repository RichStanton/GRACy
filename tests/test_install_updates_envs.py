"""Re-running install.sh brings each existing env to exactly its lock (#195, #231).

From #195 on, each env step changes an env that's already installed, so "already installed" can't mean
"leave it". #195 updated a changed env with `conda install --file`, which adds and replaces but never
removes, so an updated env kept what its lock dropped (#231: libpython beside a newer python; the tools
env kept every moved tool's old copy). Now an env is compared with its lock (`conda list --explicit
--md5` against the lock's package lines): equal, it's left alone; different, it's rebuilt. The rebuild
moves the old env aside, creates the env at its real path (a conda env can't be moved), and on failure
puts the old one back; an interrupted rebuild's leftover `<env>.old` is restored on the next run.

Runs the real install.sh in a scratch tree with a fake conda that keeps each env's packages in
`<env>/conda-meta/packages` and records its calls.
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
cmd=$1; prefix=""; file=""; args=("$@")
for ((i = 0; i < ${#args[@]}; i++)); do
  case "${args[$i]}" in -p) prefix=${args[$((i+1))]};; --file) file=${args[$((i+1))]};; esac
done
case "$cmd" in
list)   # list -p <prefix> --explicit --md5: the env's packages, as a lock lists them
  echo "# platform: linux-64"; echo "@EXPLICIT"; cat "$prefix/conda-meta/packages"; exit 0;;
create|install)
  mkdir -p "$prefix/conda-meta" "$prefix/bin"
  if [ -n "$FAIL_CREATE" ]; then echo "partial" > "$prefix/conda-meta/packages"; exit 1; fi
  grep '^http' "$file" >> "$prefix/conda-meta/packages"
  for b in python samtools bedtools spades.py ragout lofreq; do touch "$prefix/bin/$b"; chmod +x "$prefix/bin/$b"; done
  exit 0;;
esac
exit 0
"""


class InstallBringsEachEnvToItsLock(unittest.TestCase):

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="install_envs_")
        self.addCleanup(shutil.rmtree, self.root)
        for rel in ("install.sh", "src/.GRACy_main.py", "src/scripts/utils/check_install_path.sh",
                    "src/scripts/utils/check_condarc.sh"):
            os.makedirs(os.path.dirname(os.path.join(self.root, rel)), exist_ok=True)
            shutil.copy(os.path.join(REPO, rel), os.path.join(self.root, rel))
        os.makedirs(os.path.join(self.root, "envs"))
        for env in ENVS:
            self.write("envs/%s.lock" % env, "# envs/%s.lock: generated\n@EXPLICIT\n%s" % (env, self.packages(env)))
        self.log = os.path.join(self.root, "conda_calls.txt")
        conda = self.write("src/miniforge/bin/conda", FAKE_CONDA % {"log": self.log})
        os.chmod(conda, os.stat(conda).st_mode | stat.S_IXUSR)
        self.home = tempfile.mkdtemp(prefix="install_envs_home_")
        self.addCleanup(shutil.rmtree, self.home)

    @staticmethod
    def packages(env):
        return ("https://conda.anaconda.org/conda-forge/linux-64/%s-1.0-0.conda#aa\n"
                "https://conda.anaconda.org/conda-forge/linux-64/lib%s-2.0-0.conda#bb\n" % (env, env))

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def read(self, rel):
        with open(os.path.join(self.root, rel)) as fh:
            return fh.read()

    def installed(self, env, packages=None, folder=None):
        """An installed env holding `packages` (default: exactly its lock's)."""
        folder = folder or ENVS[env][0]
        binary = self.write("src/%s/bin/%s" % (folder, ENVS[env][1]), "")
        os.chmod(binary, os.stat(binary).st_mode | stat.S_IXUSR)
        self.write("src/%s/conda-meta/packages" % folder, self.packages(env) if packages is None else packages)

    def all_installed(self):
        for env in ENVS:
            self.installed(env)

    def install(self, **env):
        environ = dict(os.environ, HOME=self.home, **env)
        out = subprocess.run(["bash", "install.sh"], cwd=self.root, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, universal_newlines=True, timeout=120, env=environ)
        calls = open(self.log).read().splitlines() if os.path.exists(self.log) else []
        return out.stdout, calls

    def changes(self, calls, folder):
        """The calls that install into the env (create or install), not the ones that read it."""
        return [c for c in calls if c.split()[0] in ("create", "install") and "./src/%s " % folder in c + " "]

    def test_an_env_matching_its_lock_is_left_alone(self):
        self.all_installed()
        out, calls = self.install()
        for env, (folder, _check) in ENVS.items():
            self.assertEqual(self.changes(calls, folder), [], out)
            self.assertIn("%s env up to date" % folder, out)

    def test_an_env_with_a_package_its_lock_lacks_is_rebuilt_from_the_lock(self):
        # #231: what `conda install --file` left behind (libpython beside a newer python; a moved tool).
        self.all_installed()
        extra = "https://conda.anaconda.org/conda-forge/linux-64/libpython-3.11.18-0.conda#cc\n"
        self.installed("current", self.packages("current") + extra)
        out, calls = self.install()
        (call,) = self.changes(calls, "condaCurrent")
        self.assertRegex(call, r"^create .*-p \./src/condaCurrent .*--file \./envs/current\.lock")
        self.assertEqual(self.read("src/condaCurrent/conda-meta/packages"), self.packages("current"))
        self.assertFalse(os.path.exists(os.path.join(self.root, "src", "condaCurrent.old")))
        self.assertIn("Rebuilding the current env (condaCurrent): its packages differ from envs/current.lock", out)
        self.assertIn("condaCurrent env rebuilt", out)
        for env, (folder, _check) in ENVS.items():
            if env != "current":
                self.assertEqual(self.changes(calls, folder), [], folder)

    def test_an_env_whose_lock_changed_is_rebuilt(self):
        self.all_installed()
        self.installed("tools", self.packages("tools").replace("1.0-0", "0.9-0"))
        out, calls = self.install()
        self.assertEqual(len(self.changes(calls, "condaTools")), 1, calls)
        self.assertEqual(self.read("src/condaTools/conda-meta/packages"), self.packages("tools"))

    def test_a_failed_rebuild_puts_the_old_env_back(self):
        self.all_installed()
        old = self.packages("current") + "https://conda.anaconda.org/conda-forge/linux-64/extra-1-0.conda#dd\n"
        self.installed("current", old)
        out, _calls = self.install(FAIL_CREATE="1")
        self.assertEqual(self.read("src/condaCurrent/conda-meta/packages"), old)
        self.assertTrue(os.access(os.path.join(self.root, "src/condaCurrent/bin/samtools"), os.X_OK))
        self.assertFalse(os.path.exists(os.path.join(self.root, "src", "condaCurrent.old")))
        self.assertIn("condaCurrent env could not be rebuilt", out)

    def test_an_interrupted_rebuild_is_restored_then_retried(self):
        # A run stopped mid-rebuild: the old env aside, a partial new one (no check binary) in place.
        self.all_installed()
        shutil.rmtree(os.path.join(self.root, "src", "condaCurrent"))
        old = self.packages("current") + "https://conda.anaconda.org/conda-forge/linux-64/extra-1-0.conda#dd\n"
        self.installed("current", old, folder="condaCurrent.old")
        self.write("src/condaCurrent/conda-meta/packages", "partial\n")
        out, calls = self.install()
        self.assertIn("Restored the current env (condaCurrent) from an interrupted rebuild", out)
        self.assertEqual(len(self.changes(calls, "condaCurrent")), 1, calls)   # then rebuilt, as it differs
        self.assertEqual(self.read("src/condaCurrent/conda-meta/packages"), self.packages("current"))
        self.assertFalse(os.path.exists(os.path.join(self.root, "src", "condaCurrent.old")))

    def test_a_leftover_old_env_beside_a_finished_rebuild_is_deleted(self):
        self.all_installed()
        self.installed("current", self.packages("current") + "x\n", folder="condaCurrent.old")
        out, calls = self.install()
        self.assertEqual(self.changes(calls, "condaCurrent"), [], calls)
        self.assertFalse(os.path.exists(os.path.join(self.root, "src", "condaCurrent.old")))
        self.assertIn("condaCurrent env up to date", out)

    def test_a_missing_env_is_created(self):
        self.all_installed()
        shutil.rmtree(os.path.join(self.root, "src", "condaLofreq"))
        out, calls = self.install()
        (call,) = self.changes(calls, "condaLofreq")
        self.assertRegex(call, r"^create .*-p \./src/condaLofreq .*--file \./envs/lofreq\.lock")
        self.assertIn("condaLofreq env successfully installed", out)

    def test_no_lock_copy_is_kept_in_the_env(self):
        # #231: the env's own packages are what's compared; the #195 copy is no longer written.
        self.all_installed()
        shutil.rmtree(os.path.join(self.root, "src", "condaLofreq"))
        self.install()
        self.assertFalse(os.path.exists(os.path.join(self.root, "src", "condaLofreq", ".gracy-env.lock")))
        self.assertNotIn("gracy-env.lock", self.read("install.sh"))


if __name__ == "__main__":
    unittest.main()
