#!/bin/bash
# smoke_snpcalling.sh — end-to-end smoke test of the SNP-calling module (#68). Thin wrapper around
# smoke_snpcalling.py: bundled interpreter, headless Qt, outer time budget. ~1 min per run.
# Usage: bash tests/harness/smoke_snpcalling.sh [--twice] [--golden M] [--record M] [--outputs DIR...]
#        [--with-failing-sample [--via-window]] [--no-dedup] [--read-length N]
set -u
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="$REPO/src/condaApp/bin/python"   # GRACy's own Python (#193)
[ -x "$PY" ] || { echo "FATAL: bundled interpreter not found at $PY — run install.sh first"; exit 2; }
export QT_QPA_PLATFORM=offscreen
TIMEOUT="${TIMEOUT:-1800}"
exec timeout "$TIMEOUT" "$PY" "$REPO/tests/harness/smoke_snpcalling.py" "$@"
