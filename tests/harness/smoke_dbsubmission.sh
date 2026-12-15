#!/bin/bash
# smoke_dbsubmission.sh — end-to-end smoke test of the ENA-submission module (#70). Thin wrapper around
# smoke_dbsubmission.py: bundled interpreter, headless Qt, outer time budget, and NO NETWORK: it runs
# under `unshare -rn` (a private network namespace with nothing in it), with an empty stdin (#90).
# curl and webin-cli are recording stubs; this never contacts ENA. ~30 s per run.
# Usage: bash tests/harness/smoke_dbsubmission.sh [--twice] [--golden M] [--record M] [--outputs DIR]
#        [--with-failing-sample [--via-window]] [--awkward-tables] [--bad-tables]
set -u
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="$REPO/src/condaApp/bin/python"   # GRACy's own Python (#193)
[ -x "$PY" ] || { echo "FATAL: bundled interpreter not found at $PY — run install.sh first"; exit 2; }
command -v unshare >/dev/null || { echo "FATAL: unshare (util-linux) not found; it provides the no-network sandbox"; exit 2; }
export QT_QPA_PLATFORM=offscreen
TIMEOUT="${TIMEOUT:-600}"
exec unshare -rn timeout "$TIMEOUT" "$PY" "$REPO/tests/harness/smoke_dbsubmission.py" "$@" < /dev/null
