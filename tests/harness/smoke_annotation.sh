#!/bin/bash
# smoke_annotation.sh — end-to-end smoke test of the annotation module (#67). Thin wrapper around
# smoke_annotation.py: bundled interpreter, headless Qt, outer time budget. ~11 min per genome.
# Usage: bash tests/harness/smoke_annotation.sh [--twice] [--golden M] [--record M] [--export-snp-fixture DIR]
#        [--with-failing-sample [--via-window]]
set -u
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="$REPO/src/condaApp/bin/python"   # GRACy's own Python (#193)
[ -x "$PY" ] || { echo "FATAL: bundled interpreter not found at $PY — run install.sh first"; exit 2; }
export QT_QPA_PLATFORM=offscreen
TIMEOUT="${TIMEOUT:-7200}"
exec timeout "$TIMEOUT" "$PY" "$REPO/tests/harness/smoke_annotation.py" "$@"
