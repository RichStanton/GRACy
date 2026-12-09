#!/bin/bash
# patch_lofreq.sh <GRACy root>: keep lofreq's call-parallel behaving as it did under Python 2.
#
# lofreq 2.1.3.1's call-parallel wrapper (lofreq2_call_pparallel.py) stops splitting the genome when
#     biggest_length < total_length/(BIN_PER_THREAD*num_threads)
# Python 2 floored that division; Python 3 doesn't, which splits the genome differently and moves the
# SNV quality threshold (48 -> 51 on merlinVar data). Restoring `//` gives the Python 2 result exactly
# (#17, ADR-0005). lofreq 2.1.5 (#198, src/condaLofreq) has the same division, and patched it splits
# the genome as patched 2.1.3.1 did. Idempotent; exits 1 if the expected code isn't found (e.g. a different lofreq).
set -u
ROOT="${1:?usage: patch_lofreq.sh <GRACy root>}"
F="$ROOT/src/condaLofreq/bin/lofreq2_call_pparallel.py"
[ -f "$F" ] || { echo "lofreq patch: $F not found"; exit 1; }
sed -i 's#total_length/(BIN_PER_THREAD\*num_threads)#total_length//(BIN_PER_THREAD*num_threads)#g' "$F"
if grep -q 'total_length/(BIN_PER_THREAD\*num_threads)' "$F" || \
   [ "$(grep -c 'total_length//(BIN_PER_THREAD\*num_threads)' "$F")" -ne 2 ]; then
    echo "lofreq patch: expected code not found in $F (different lofreq version?); not patched"
    exit 1
fi
echo "lofreq call-parallel patched for Python 2 division (ADR-0005)"
