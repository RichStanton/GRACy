"""Regression test: install.sh must provide libgomp so khmer can load (issue #11).

Background: khmer=3.0.0 (bioconda) ships a C extension (_khmer) that links against the
OpenMP runtime libgomp.so.1, but the package does not pull that runtime into this py37 env.
On a fresh install every khmer tool then dies at import:

    ImportError: libgomp.so.1: cannot open shared object file: No such file or directory

That breaks the assembly pipeline invisibly: interleave-reads.py / normalize-by-median.py
produce nothing, the de novo read set empties to 0 reads, and getBestAssembly.py aborts with
"range() arg 3 must not be zero" — the failure the #11 smoke test first surfaced.

The fix installs libgomp explicitly (conda-forge) before khmer, keeping the toolchain
self-contained rather than relying on a system gcc/libgomp being present. Two guards:

  * text guard (always runs): install.sh installs libgomp, and before khmer.
  * runtime guard (skips without the toolchain): `import khmer` actually succeeds.
"""
import os
import subprocess
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALL_SH = os.path.join(REPO, "install.sh")
CONDA_PY = os.path.join(REPO, "src", "condaCurrent", "bin", "python")   # khmer is in the current env (#200)


class InstallLibgompGuard(unittest.TestCase):
    """khmer's _khmer extension needs libgomp.so.1 at import, and the bioconda khmer package doesn't
    pull it in: the env khmer is in names it (#11; an env file and lock since #193; current since #200)."""

    def test_the_current_env_has_libgomp_with_khmer(self):
        with open(os.path.join(REPO, "envs", "current.yml")) as fh:
            self.assertRegex(fh.read(), r"(?m)^\s*- libgomp\b")
        with open(os.path.join(REPO, "envs", "current.lock")) as fh:
            lock = fh.read()
        self.assertRegex(lock, r"/libgomp-\d")
        self.assertIn("/khmer-3.0.0a3-", lock)


class KhmerImportsGuard(unittest.TestCase):
    """The real thing: on a machine with the toolchain, khmer must import."""

    @unittest.skipUnless(os.path.exists(CONDA_PY), "the current env (src/condaCurrent) not installed")
    def test_khmer_imports_in_bundled_env(self):
        result = subprocess.run(
            [CONDA_PY, "-c", "import khmer; print(khmer.__version__)"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        self.assertEqual(
            result.returncode, 0,
            "khmer failed to import in src/condaCurrent — libgomp.so.1 likely missing:\n%s"
            % result.stdout.decode(errors="replace"),
        )


if __name__ == "__main__":
    unittest.main()
