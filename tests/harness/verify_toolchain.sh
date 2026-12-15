#!/bin/bash
# verify_toolchain.sh — does each installed tool the pipeline invokes actually RUN here?
#
# Companion to verify_install.sh. That one proves the toolchain *installs*; this one proves
# the installed tools *load and run* on this machine. It exists because "installed" is not
# "runnable": the #11 smoke test found tools that install fine but then fail at run time —
#   * khmer   -> ImportError: libgomp.so.1 missing        (fixed: install libgomp, see #11)
#   * SPAdes  -> spades-core/spades-hammer segfaulted on WSL2 / modern glibc (fixed: SPAdes 4.2.0 in
#                its own env, src/condaSpades, #30 / ADR-0002)
#   * varscan -> bare `java` not on PATH -> silent no-op (fixed: #33)
#
# For every tool the pipeline runs (toolrunner.TOOLS: src/condaCurrent, src/condaTools, src/condaLegacy,
# src/condaSpades),
# and for GRACy's own Python (src/condaApp, #193),
# it runs a minimal load-level invocation (--version/--help, or the interpreter for a script)
# and classifies the result. Load-level only: it catches segfaults, missing shared libraries,
# missing binaries, and broken wrappers — NOT data-dependent runtime bugs. No data, no network,
# runs in seconds.
#
# Usage:   bash tests/harness/verify_toolchain.sh
# Exit:    0 if every tool loaded; non-zero if any SEGFAULT / MISSING-LIB / MISSING-BIN /
#          BROKEN-WRAPPER was seen. A "usage" non-zero exit (bwa, seqtk, cap3 with no args)
#          counts as loaded — the point is whether the binary runs, not its argument parsing.
set -u
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
A="$R/src/condaApp/bin"             # GRACy's own Python 3.12 (#193, ADR-0008)
CC="$R/src/condaCurrent/bin"        # each tool once its upgrade passed its bar (#61): samtools (#194), bwa, bowtie2 (#195), tabix, bgzip, picard, java, varscan (#196), bcftools (#197)
C="$R/src/condaTools/bin"           # every other tool, at its Miniconda-era version (#193)
CL="$R/src/condaLegacy/bin"          # replaced the Python 2 conda2 env (#17, ADR-0005)
CF="$R/src/condaLofreq/bin"          # lofreq 2.1.5 on htslib 1.24 (#198)
CS="$R/src/condaSpades/bin"          # SPAdes 4.2.0, its own env (#30, ADR-0002)
PY="$C/python"; PERL="$CC/perl"   # perl 5.32.1 runs every Perl script (#200)
seg=0; lib=0; missbin=0; wrap=0; ok=0

run () {  # run <env> <name> <cmd...>   — <cmd> is exactly how to load the tool
  local env="$1" name="$2"; shift 2
  # Every path in the command must exist, not just the first word: for a script run by an
  # interpreter, the interpreter's "can't open file" exit would otherwise count as loaded (#65).
  local a
  for a in "$@"; do
    case "$a" in
      "$R"/*) if [ ! -e "$a" ]; then
                printf "  %-7s %-20s MISSING-BIN: %s\n" "$env" "$name" "${a#"$R"/}"; missbin=$((missbin+1)); return
              fi ;;
    esac
  done
  local out rc
  out=$(timeout 90 "$@" </dev/null 2>&1); rc=$?
  if echo "$out" | grep -qiE "segmentation fault|core dumped" || [ "$rc" = 139 ] || [ "$rc" = 134 ]; then
    printf "  %-7s %-20s SEGFAULT (rc=%s)\n" "$env" "$name" "$rc"; seg=$((seg+1))
  elif echo "$out" | grep -qiE "cannot open shared object|error while loading shared librar|ImportError|ModuleNotFoundError"; then
    printf "  %-7s %-20s MISSING-LIB: %s\n" "$env" "$name" "$(echo "$out" | grep -ioE 'lib[^ ]*: cannot open shared object|No module named [^ ]+' | head -1)"; lib=$((lib+1))
  elif echo "$out" | grep -qiE "command not found"; then
    # A wrapper script exec'ing a tool that isn't on PATH (e.g. varscan -> bare `java`).
    # NB: a benign "setlocale: ... No such file or directory" warning is NOT this.
    printf "  %-7s %-20s BROKEN-WRAPPER: %s\n" "$env" "$name" "$(echo "$out" | grep -iE 'command not found' | head -1 | sed 's/^[^:]*: *//')"; wrap=$((wrap+1))
  else
    printf "  %-7s %-20s ok\n" "$env" "$name"; ok=$((ok+1))
  fi
}

echo "toolchain: $CC, $C"
echo "=== condaApp (GRACy's own Python, #193) ==="
run app python          "$A/python" -c "import PyQt5.QtWidgets, Bio.SeqIO, Bio.pairwise2, matplotlib, numpy, PIL, tkinter"

echo "=== condaCurrent (upgraded tools, #194) ==="
run current samtools    "$CC/samtools" --version
run current bwa         "$CC/bwa"
run current bowtie2     "$CC/bowtie2" --version
run current bowtie2-build "$CC/python" "$CC/bowtie2-build" --version   # #!/usr/bin/env python3 wrapper
run current bgzip       "$CC/bgzip" --version
run current tabix       "$CC/tabix" --version
run current java        "$CC/java" -version
run current webin-cli   "$CC/java" -jar "$R/src/scripts/dbsubmission/utils/webin-cli-4.2.0.jar" -version   # ENA submission's, on this java (#196)
# picard and varscan as the runner starts them: their jars on this java, not bioconda's wrappers (#356)
PICARD_JAR=$(ls -d "$R"/src/condaCurrent/share/picard-*/picard.jar 2>/dev/null | tail -1)
VARSCAN_JAR=$(ls -d "$R"/src/condaCurrent/share/varscan-*/VarScan.jar 2>/dev/null | tail -1)
run current picard      "$CC/java" -Xms512m -Xmx2g -jar "${PICARD_JAR:-$R/src/condaCurrent/share/picard-*/picard.jar}" SortVcf --version
run current varscan     "$CC/java" -Xms1g -Xmx2g -jar "${VARSCAN_JAR:-$R/src/condaCurrent/share/varscan-*/VarScan.jar}"
run current bcftools    "$CC/bcftools" --version
run current perl        "$CC/perl" -e 'require Getopt::Std; require threads'   # GapFiller's (#200)
run current curl        "$CC/curl" --version

echo "=== condaTools (every other tool, #193) ==="
run tools bedtools      "$C/bedtools" --version
run current cap3        "$CC/cap3"
run current cd-hit-est  "$CC/cd-hit-est" -h
run current cutadapt    "$CC/cutadapt" --version
run current exonerate   "$CC/exonerate" --version
run current lastz       "$CC/lastz" --version
run current blastn      "$CC/blastn" -version
run current tblastn     "$CC/tblastn" -version
run current makeblastdb "$CC/makeblastdb" -version
run current fastq_to_fasta "$CC/fastq_to_fasta" -h
run current fastuniq    "$CC/fastuniq"
run current jellyfish   "$CC/jellyfish" --version
run current seqtk       "$CC/seqtk"
run current trim_galore "$PERL" "$CC/trim_galore" --version
run current prinseq     "$PERL" "$CC/prinseq-lite.pl" --version
run current interleave  "$CC/python" "$CC/interleave-reads.py" --help
run current normalize   "$CC/python" "$CC/normalize-by-median.py" --help

echo "=== condaSpades (SPAdes 4.2.0, ADR-0002) ==="
run spades spades.py    "$CS/python" "$CS/spades.py" --version      # as toolrunner runs it
# The binary that runs the assembly. It takes a config file and segfaults with no arguments at all,
# so it's given one that doesn't exist: it loads, reports the file can't be read, and exits 2.
run spades spades-core  "$CS/spades-core" no-such-config.info

echo "=== condaLegacy (Python 3.6; ex-conda2 tools, ADR-0005) ==="
run lofreq lofreq       "$CF/lofreq" version
run legacy nucmer       "$CL/nucmer" --version
run legacy show-coords  "$CL/show-coords"
run legacy ragout       "$CL/python" "$CL/ragout" --help

echo
echo "SUMMARY: ok=$ok  SEGFAULT=$seg  MISSING-LIB=$lib  MISSING-BIN=$missbin  BROKEN-WRAPPER=$wrap"
[ $((seg+lib+missbin+wrap)) -eq 0 ]
