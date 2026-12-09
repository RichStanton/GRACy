#!/bin/bash
# compare_scaffold_builder.sh — the Python 3 port of scaffold_builder.py vs the Python 2 original
# (#17 PR 1, ADR-0005 decision 6), with real nucmer/show-coords, on real stage-3 inputs.
#
# Needs the Python 2 env (src/conda2) — run it before that env is removed (#17 PR 2).
# The Python 2 original is taken from git at ORIGINAL_REF (the last commit before the port).
#
# Usage:  bash tests/harness/compare_scaffold_builder.sh
# Cases:  tests/fixtures/scaffold_builder/{golden,var,full}/in/query.fasta[.gz], against the
#         centre reference (golden, var) or the whole Merlin genome (full).
# Pass:   every output file byte-identical for every case.
set -u
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ORIGINAL_REF="${ORIGINAL_REF:-55418de}"
PY2="$REPO/src/conda2/bin/python"
PY3="$REPO/src/condaApp/bin/python"
[ -x "$PY2" ] || { echo "FATAL: Python 2 env not found at $PY2"; exit 2; }
WORK="$(mktemp -d "${TMPDIR:-/tmp}/compare_sb_XXXXXX")"
git -C "$REPO" show "$ORIGINAL_REF:src/scripts/assembly/utils/scaffold_builder.py" > "$WORK/scaffold_builder_py2.py" \
    || { echo "FATAL: can't read the original at $ORIGINAL_REF"; exit 2; }

status=0
for case in golden var full; do
    ref="$REPO/data/merlinReference/merlinGenome_190000_200000_f.txt"
    [ "$case" = full ] && ref="$REPO/data/merlinReference/hcmv_genome.fasta"
    # Both versions run in the SAME folder (run/), one after the other, because show-coords
    # records its inputs' absolute paths in line 1 of the .coords file.
    mkdir -p "$WORK/$case/in" "$WORK/$case/run"
    q="$REPO/tests/fixtures/scaffold_builder/$case/in/query.fasta"
    if [ -f "$q.gz" ]; then gunzip -c "$q.gz" > "$WORK/$case/in/query.fasta"; else cp "$q" "$WORK/$case/in/query.fasta"; fi
    cp "$ref" "$WORK/$case/in/ref.fasta"
    (cd "$WORK/$case/run" && "$PY2" "$WORK/scaffold_builder_py2.py" "$REPO/" -q ../in/query.fasta -r ../in/ref.fasta -p sb2 > ../py2.log 2>&1)
    e2=$?
    mv "$WORK/$case/run" "$WORK/$case/py2" && mkdir "$WORK/$case/run"
    (cd "$WORK/$case/run" && "$PY3" "$REPO/src/scripts/assembly/utils/scaffold_builder.py" "$REPO/" -q ../in/query.fasta -r ../in/ref.fasta -p sb2 > ../py3.log 2>&1)
    e3=$?
    mv "$WORK/$case/run" "$WORK/$case/py3"
    if [ $e2 -ne 0 ] || [ $e3 -ne 0 ]; then
        echo "$case: FAIL (exit codes py2=$e2 py3=$e3; logs in $WORK/$case)"; status=1; continue
    fi
    if diff -r "$WORK/$case/py2" "$WORK/$case/py3" > "$WORK/$case/diff.txt"; then
        echo "$case: IDENTICAL ($(find "$WORK/$case/py2" -type f | wc -l) output files)"
    else
        echo "$case: DIFFERENT (see $WORK/$case/diff.txt)"; status=1
    fi
done
echo "work dir: $WORK"
exit $status
