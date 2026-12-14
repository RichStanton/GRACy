#!/bin/bash
# smoke_pipeline.sh — end-to-end smoke test of the one-command pipeline (#234). Thin wrapper around
# smoke_pipeline.py: bundled interpreter, outer time budget. Memory-heavy (assembly): run it alone.
# Usage: bash tests/harness/smoke_pipeline.sh [--resume] [--run-dir DIR] [--threads N] [--memory-gb N] [--outputs DIR]
set -u
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="$REPO/src/condaApp/bin/python"   # GRACy's own Python (#193)
[ -x "$PY" ] || { echo "FATAL: bundled interpreter not found at $PY — run install.sh first"; exit 2; }
export SOURCE_DATE_EPOCH=0
TIMEOUT="${TIMEOUT:-14400}"
exec timeout "$TIMEOUT" "$PY" "$REPO/tests/harness/smoke_pipeline.py" "$@"
