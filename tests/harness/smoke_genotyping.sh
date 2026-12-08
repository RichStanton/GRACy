#!/bin/bash
# smoke_genotyping.sh — end-to-end smoke test of the genotyping module (#66). Thin wrapper around
# smoke_genotyping.py: bundled interpreter, headless Qt, outer time budget. memory-heavy (jellyfish ~9.3 GB peak; see the .py's Memory note).
# Usage: bash tests/harness/smoke_genotyping.sh [--twice] [--golden M] [--record M] [--outputs DIR...]
#        [--with-failing-sample [--via-window]]
set -u
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="$REPO/src/condaApp/bin/python"   # GRACy's own Python (#193)
[ -x "$PY" ] || { echo "FATAL: bundled interpreter not found at $PY — run install.sh first"; exit 2; }
export QT_QPA_PLATFORM=offscreen
TIMEOUT="${TIMEOUT:-1800}"
exec timeout "$TIMEOUT" "$PY" "$REPO/tests/harness/smoke_genotyping.py" "$@"
