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
import re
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
  # fail_<folder> and differ_<folder> hold how many more creates of that env break off (no programs), or
  # install its programs but not the lock's packages.
  for how in fail differ; do
    counter="%(root)s/${how}_$(basename "$prefix")"
    left=$(cat "$counter" 2>/dev/null || echo 0)
    if [ "$left" -gt 0 ]; then echo $((left - 1)) > "$counter"; eval "$how=1"; fi
  done
  if [ -n "$fail" ]; then
    # why_<folder>, if there, holds what each failing create prints, a line each, used up in turn (#398).
    why="%(root)s/why_$(basename "$prefix")"; said="Connection broken: IncompleteRead"
    if [ -s "$why" ]; then said=$(head -1 "$why"); tail -n +2 "$why" > "$why.next"; mv "$why.next" "$why"; fi
    echo "partial" > "$prefix/conda-meta/packages"; echo "Preparing transaction: done"; echo -e "$said"; exit 1
  fi
  grep '^http' "$file" | if [ -n "$differ" ]; then head -1; else cat; fi >> "$prefix/conda-meta/packages"
  for b in python samtools bedtools spades.py ragout lofreq; do touch "$prefix/bin/$b"; chmod +x "$prefix/bin/$b"; done
  case "$prefix" in *condaLofreq) cp "%(root)s/wrapper.py" "$prefix/bin/lofreq2_call_pparallel.py";; esac
  exit 0;;
esac
exit 0
"""


# Downloads an installer that puts the fake conda at its -p prefix, or breaks off half way. Like the real
# one, the installer refuses a prefix that exists.
FAKE_WGET = r"""#!/bin/bash
echo "$*" >> "%(root)s/wget_calls"
while [ $# -gt 0 ]; do [ "$1" = -O ] && out=$2; shift; done
if [ -n "$BREAK_OFF" ]; then echo 'exit 0  # cut sh' > "$out"; echo "Read error (Connection reset by peer)" >&2; exit 4; fi
cat > "$out" <<'INSTALLER'
[ -e "$3" ] && { echo "ERROR: File or directory already exists: '$3'"; exit 1; }
mkdir -p "$3/bin"; cp "%(root)s/miniforge_conda" "$3/bin/conda"; chmod +x "$3/bin/conda"
INSTALLER
"""

# The two divisions patch_lofreq.sh restores (ADR-0005), as lofreq's call-parallel wrapper has them.
WRAPPER = "a = total_length/(BIN_PER_THREAD*num_threads)\nb = total_length/(BIN_PER_THREAD*num_threads)\n"


class ScratchInstall(unittest.TestCase):
    """The real install.sh in a scratch tree, with a fake conda."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="install_envs_")
        self.addCleanup(shutil.rmtree, self.root)
        for rel in ("install.sh", "src/.GRACy_main.py", "src/scripts/utils/check_install_path.sh",
                    "src/scripts/utils/check_condarc.sh", "src/scripts/utils/patch_lofreq.sh"):
            os.makedirs(os.path.dirname(os.path.join(self.root, rel)), exist_ok=True)
            shutil.copy(os.path.join(REPO, rel), os.path.join(self.root, rel))
        self.write("wrapper.py", WRAPPER)
        os.makedirs(os.path.join(self.root, "envs"))
        for env in ENVS:
            self.write("envs/%s.lock" % env, "# envs/%s.lock: generated\n@EXPLICIT\n%s" % (env, self.packages(env)))
        self.log = os.path.join(self.root, "conda_calls.txt")
        conda = self.write("src/miniforge/bin/conda", FAKE_CONDA % {"log": self.log, "root": self.root})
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
        if env == "lofreq":
            self.write("src/%s/bin/lofreq2_call_pparallel.py" % folder, WRAPPER)

    def all_installed(self):
        for env in ENVS:
            self.installed(env)

    def creates_that(self, how, env, times, saying=()):
        """The next `times` creates of `env` "fail" (break off) or "differ" (from the lock). A failing
        create prints the next of `saying`, or a dropped download's error when they run out."""
        self.write("%s_%s" % (how, ENVS[env][0]), "%d\n" % times)
        if saying:
            self.write("why_%s" % ENVS[env][0], "".join(s + "\n" for s in saying))

    def install(self, **env):
        environ = dict(os.environ, HOME=self.home, **env)
        out = subprocess.run(["bash", "install.sh"], cwd=self.root, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, universal_newlines=True, timeout=120, env=environ)
        self.exit = out.returncode
        calls = []
        if os.path.exists(self.log):
            with open(self.log) as fh:
                calls = fh.read().splitlines()
            os.remove(self.log)   # each run's own calls
        return out.stdout, calls

    def changes(self, calls, folder):
        """The calls that install into the env (create or install), not the ones that read it."""
        return [c for c in calls if c.split()[0] in ("create", "install") and "./src/%s " % folder in c + " "]


class InstallBringsEachEnvToItsLock(ScratchInstall):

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
        self.creates_that("fail", "current", 2)
        out, _calls = self.install()
        self.assertEqual(self.read("src/condaCurrent/conda-meta/packages"), old)
        self.assertTrue(os.access(os.path.join(self.root, "src/condaCurrent/bin/samtools"), os.X_OK))
        self.assertFalse(os.path.exists(os.path.join(self.root, "src", "condaCurrent.old")))
        self.assertIn("condaCurrent env could not be rebuilt", out)
        self.assertEqual(self.exit, 1)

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


class InstallSaysWhetherItIsComplete(ScratchInstall):
    """The last lines and the exit code say whether everything is installed, after one retry of an env
    that failed (#283: a dropped download left condaCurrent out, with exit 0 and no word at the end)."""

    COMPLETE = "GRACy is installed: every environment is up to date."

    def test_an_env_that_fails_once_is_tried_once_more(self):
        self.creates_that("fail", "current", 1)
        out, calls = self.install()
        self.assertEqual(len(self.changes(calls, "condaCurrent")), 2, calls)
        self.assertIn("condaCurrent env failed to install; trying once more....\n", out)
        self.assertIn("condaCurrent env successfully installed\n", out)
        self.assertEqual(self.read("src/condaCurrent/conda-meta/packages"), self.packages("current"))
        self.assertEqual(out.splitlines()[-1], self.COMPLETE)
        self.assertEqual(self.exit, 0)

    def assert_incomplete(self, out, *parts):
        """The run failed, and its last lines name exactly `parts`."""
        self.assertEqual(out.splitlines()[-len(parts) - 3:],
                         ["GRACy's installation is INCOMPLETE:"] + ["  " + part for part in parts] +
                         ["Run `bash install.sh` again: it keeps what is already installed and retries the rest.",
                          "If the same part fails again, the reason is above and in src/installation.log."])
        self.assertNotIn(self.COMPLETE, out)
        self.assertEqual(self.exit, 1)

    def test_an_env_that_fails_twice_is_named_at_the_end_and_the_next_run_installs_only_it(self):
        self.creates_that("fail", "current", 2)
        out, calls = self.install()
        self.assertEqual(len(self.changes(calls, "condaCurrent")), 2, calls)
        self.assertFalse(os.path.exists(os.path.join(self.root, "src", "condaCurrent")))
        for env, (folder, _check) in ENVS.items():
            if env != "current":
                self.assertIn("%s env successfully installed\n" % folder, out)
        self.assert_incomplete(out, "condaCurrent: not installed")
        out, calls = self.install()
        self.assertEqual([c.split()[4] for c in calls if c.startswith("create")], ["./src/condaCurrent"])
        self.assertEqual((out.splitlines()[-1], self.exit), (self.COMPLETE, 0))

    def test_a_rebuild_that_fails_twice_keeps_the_old_env_and_says_so(self):
        self.all_installed()
        old = self.packages("tools").replace("1.0-0", "0.9-0")
        self.installed("tools", old)
        self.creates_that("fail", "tools", 2)
        out, calls = self.install()
        self.assertEqual(len(self.changes(calls, "condaTools")), 2, calls)
        self.assertEqual(self.read("src/condaTools/conda-meta/packages"), old)
        self.assert_incomplete(out, "condaTools: not rebuilt; the old version is kept")

    def test_a_new_env_that_differs_from_its_lock_is_not_installed(self):
        # Its programs are there, so it passed the old check, which only looked for one of them.
        self.creates_that("differ", "current", 2)
        out, _calls = self.install()
        self.assert_incomplete(out, "condaCurrent: not installed")
        self.assertFalse(os.path.exists(os.path.join(self.root, "src", "condaCurrent")))
        self.assertIn("condaCurrent: its packages differ from envs/current.lock", self.read("src/installation.log"))

    def test_a_lofreq_that_cannot_be_patched_is_named(self):
        self.all_installed()
        self.write("src/condaLofreq/bin/lofreq2_call_pparallel.py", "another lofreq\n")
        out, _calls = self.install()
        self.assert_incomplete(out, "LoFreq: call-parallel not patched")
        self.assertIn("lofreq patch: expected code not found", out)
        self.assertIn("lofreq patch: expected code not found", self.read("src/installation.log"))

    def test_a_lofreq_without_its_wrapper_is_named(self):
        self.all_installed()
        os.remove(os.path.join(self.root, "src/condaLofreq/bin/lofreq2_call_pparallel.py"))
        out, _calls = self.install()
        self.assert_incomplete(out, "LoFreq: call-parallel not patched")

    def test_a_missing_lofreq_is_named_once(self):
        self.all_installed()
        shutil.rmtree(os.path.join(self.root, "src", "condaLofreq"))
        self.creates_that("fail", "lofreq", 2)
        out, _calls = self.install()
        self.assert_incomplete(out, "condaLofreq: not installed")

    def test_several_failures_are_all_named_after_the_condarc_notice(self):
        with open(os.path.join(self.home, ".condarc"), "w") as fh:
            fh.write("channels:\n  - bioconda\n  - defaults\n")
        self.creates_that("fail", "current", 2)
        self.creates_that("fail", "legacy", 2)
        out, _calls = self.install(XDG_CONFIG_HOME=os.path.join(self.home, ".config"))
        self.assertIn("lists Anaconda's `defaults` channel", out)
        self.assert_incomplete(out, "condaCurrent: not installed", "condaLegacy: not installed")

    def test_a_broken_off_miniforge_download_is_not_reused(self):
        # wget -O leaves what it got so far; the next run took that file for the installer.
        shutil.rmtree(os.path.join(self.root, "src", "miniforge"))
        os.chmod(self.write("stubs/wget", FAKE_WGET % {"root": self.root}), 0o755)
        path = os.path.join(self.root, "stubs") + os.pathsep + os.environ["PATH"]
        self.write("miniforge_conda", FAKE_CONDA % {"log": self.log, "root": self.root})

        out, calls = self.install(PATH=path, BREAK_OFF="1")
        self.assert_incomplete(out, "Miniforge: not installed")
        self.assertEqual(calls, [])
        self.assertEqual([f for f in os.listdir(os.path.join(self.root, "src")) if "iniforge" in f], [])
        self.assertIn("Read error (Connection reset by peer)", self.read("src/installation.log"))

        out, _calls = self.install(PATH=path)
        self.assertIn("Miniforge successfully installed\n", out)
        self.assertEqual((out.splitlines()[-1], self.exit), (self.COMPLETE, 0))
        with open(os.path.join(self.root, "wget_calls")) as fh:
            self.assertEqual(len(fh.readlines()), 2)

    def test_what_a_failed_miniforge_install_left_does_not_block_the_next_run(self):
        # A partial installer kept by an earlier GRACy, and a half-made folder, which Miniforge refuses.
        shutil.rmtree(os.path.join(self.root, "src", "miniforge"))
        self.write("src/miniforge/half", "")
        with open(os.path.join(REPO, "install.sh")) as fh:
            version = re.search(r'^MINIFORGE_VERSION="(.*)"', fh.read(), re.M).group(1)
        self.write("src/Miniforge3-%s-Linux-x86_64.sh" % version, "exit 1\n")
        os.chmod(self.write("stubs/wget", FAKE_WGET % {"root": self.root}), 0o755)
        path = os.path.join(self.root, "stubs") + os.pathsep + os.environ["PATH"]
        self.write("miniforge_conda", FAKE_CONDA % {"log": self.log, "root": self.root})
        out, _calls = self.install(PATH=path)
        self.assert_incomplete(out, "Miniforge: not installed")
        out, _calls = self.install(PATH=path)
        self.assertEqual((out.splitlines()[-1], self.exit), (self.COMPLETE, 0))


if __name__ == "__main__":
    unittest.main()
