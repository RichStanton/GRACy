#!/bin/bash
# verify_install.sh — install GRACy from a fresh clone and check every env against its lock.
#
# The heavy counterpart to tests/test_envs.py (#193, ADR-0008): that one proves the env files,
# locks and install.sh say the right things; this proves they install on this machine. It clones
# the repo's committed HEAD into a throwaway folder, runs that clone's install.sh, then checks that
# each env install.sh installs (condaApp, condaCurrent, condaTools, condaSpades, condaLegacy, condaLofreq) holds exactly the builds its lock names,
# that nothing came from Anaconda's own channels, and that the clone's verify_toolchain.sh passes.
#
# Usage:   bash tests/harness/verify_install.sh [workdir]
#   workdir  optional; defaults to a mktemp dir. The clone is left there (it is a usable install:
#            run its smoke tests with its own tests/harness/*.sh); rm -rf it when done.
# Runs for many minutes and downloads ~130 MB (Miniforge) plus a few GB of packages. Network required.
# Only committed files are tested: commit first.
set -u
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
WORKDIR="${1:-$(mktemp -d "${TMPDIR:-/tmp}/gracy-install-verify.XXXXXX")}"
CLONE="$WORKDIR/GRACy"
fail=0

echo "cloning $(git -C "$REPO" rev-parse --short HEAD) into $CLONE ..."
git clone -q "$REPO" "$CLONE" || { echo "FATAL: git clone failed"; exit 2; }
# The reads the smoke tests use are tracked, so the clone has them too.

CONDARC_BEFORE="$(cat "$HOME/.condarc" 2>/dev/null | md5sum)"
echo "running install.sh (this takes several minutes) ..."
( cd "$CLONE" && bash install.sh ) > "$WORKDIR/install.out" 2>&1
echo "install.sh exit $? (output: $WORKDIR/install.out)"

for spec in app:condaApp current:condaCurrent tools:condaTools spades:condaSpades legacy:condaLegacy lofreq:condaLofreq; do
  env=${spec%%:*}; folder=${spec#*:}
  if ! test -d "$CLONE/src/$folder/conda-meta"; then
    echo "  $folder: NOT INSTALLED"; fail=$((fail+1)); continue
  fi
  # The env's builds, as an explicit list, against the lock (both without comments, sorted).
  diff <(grep '^http' "$CLONE/envs/$env.lock" | sed 's/#.*//' | sort) \
       <("$CLONE/src/miniforge/bin/conda" list -p "$CLONE/src/$folder" --explicit | grep '^http' | sed 's/#.*//' | sort) \
       > "$WORKDIR/$env.diff"
  if [ -s "$WORKDIR/$env.diff" ]; then
    echo "  $folder: DIFFERS from envs/$env.lock ($(grep -c '^[<>]' "$WORKDIR/$env.diff") lines: $WORKDIR/$env.diff)"; fail=$((fail+1))
  else
    echo "  $folder: matches envs/$env.lock ($(grep -c '^http' "$CLONE/envs/$env.lock") packages)"
  fi
  if "$CLONE/src/miniforge/bin/conda" list -p "$CLONE/src/$folder" --explicit | grep -q "repo.anaconda.com"; then
    echo "  $folder: has packages from Anaconda's own channels"; fail=$((fail+1))
  fi
done
# The old installer wrote ~/.condarc (`conda config --add channels bioconda`); this one must not.
if [ "$(cat "$HOME/.condarc" 2>/dev/null | md5sum)" != "$CONDARC_BEFORE" ]; then
  echo "  install.sh changed ~/.condarc"; fail=$((fail+1))
else
  echo "  ~/.condarc untouched"
fi

echo
echo "=== verify_toolchain.sh in the clone ==="
bash "$CLONE/tests/harness/verify_toolchain.sh" || fail=$((fail+1))

echo
echo "SUMMARY: $( [ "$fail" -eq 0 ] && echo "PASS" || echo "FAIL ($fail)" )   (clone kept at $CLONE)"
[ "$fail" -eq 0 ]
