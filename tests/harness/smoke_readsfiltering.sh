#!/bin/bash
# smoke_readsfiltering.sh — end-to-end smoke test of the reads-filtering module (#69). Thin wrapper around
# smoke_readsfiltering.py: bundled interpreter, headless Qt, outer time budget. ~1.5 min per run.
# Usage: bash tests/harness/smoke_readsfiltering.sh [--twice] [--golden M] [--record M] [--outputs DIR...]
#        [--with-failing-sample [--via-window]]
set -u
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="$REPO/src/condaApp/bin/python"   # GRACy's own Python (#193)
[ -x "$PY" ] || { echo "FATAL: bundled interpreter not found at $PY — run install.sh first"; exit 2; }
export QT_QPA_PLATFORM=offscreen
# The coverage plots' date, fixed (#238): matplotlib's PDF date ends in the machine's time zone
# (`+01'00'` or `Z`), and a suffix of another length moves every byte offset after it.
export SOURCE_DATE_EPOCH=0
TIMEOUT="${TIMEOUT:-1800}"
exec timeout "$TIMEOUT" "$PY" "$REPO/tests/harness/smoke_readsfiltering.py" "$@"
