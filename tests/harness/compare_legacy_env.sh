#!/bin/bash
# compare_legacy_env.sh — each tool moved from src/conda2 (Python 2) to src/condaLegacy (Python 3.6)
# must behave identically on real inputs (#17 PR 2, ADR-0005 decision 6).
#
# Needs BOTH envs, so run it before deleting src/conda2. Inputs come from a finished merlinVar smoke
# run (it has real variants):
#     bash tests/harness/smoke_assembly.sh --variant-reads --run-dir <RUN>
#     bash tests/harness/compare_legacy_env.sh <RUN>
#
# Compared, same command in both envs, same working folder (some tools record paths):
#   bcftools consensus  stage-4 portion 2: its 28 filtered variants applied to its reference
#   lofreq call-parallel stage-6 dedupped.bam vs the sample's genome (the SNP-calling arguments)
#   nucmer + show-coords centre scaffold vs centre reference (tests/fixtures/scaffold_builder/var)
#   ragout              2.2 (conda2) vs 2.3 (condaLegacy) on the stage-2 assembly vs HCMV reference.
#                        The one EXPECTED to be allowed to differ (version change); a difference is
#                        reported, not failed, and is assessed under ADR-0005 decision 7.
# Ignored: VCF header lines that record the date, the command line or the tool's version/paths.
set -u
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RUN="$(cd "${1:?usage: compare_legacy_env.sh <merlinVar smoke run dir>}" && pwd)"
OLD="$REPO/src/conda2/bin"; NEW="$REPO/src/condaLegacy/bin"; BASE="$REPO/src/condaTools/bin"
for d in "$OLD" "$NEW"; do [ -d "$d" ] || { echo "FATAL: $d not found"; exit 2; }; done
S="$RUN/merlin"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/compare_legacy_XXXXXX")"
status=0

# run_both <name> <command template using $BIN>: runs in $WORK/<name>/run with BIN=old, then new.
run_both () {
  local name="$1" cmd="$2"
  mkdir -p "$WORK/$name"
  for side in old new; do
    local bin="$OLD"; [ "$side" = new ] && bin="$NEW"
    rm -rf "$WORK/$name/run"; cp -r "$WORK/$name/in" "$WORK/$name/run"
    (cd "$WORK/$name/run" && PATH="$bin:$BASE:$PATH" BIN="$bin" bash -c "$cmd" > ../$side.log 2>&1)
    echo $? > "$WORK/$name/$side.exit"
    mv "$WORK/$name/run" "$WORK/$name/$side"
  done
}
clean () {  # strip lines that legitimately differ between runs/envs
  grep -vE '^##(fileDate|source|cmdline|reference|bcftools_|lofreq|ragout|filter=|INFO=<ID=.*source)' "$1" | grep -vE '^#.*(Date|date)'
}
compare () {  # compare <name> <file...> [allowed]
  local name="$1"; shift; local allowed=""; [ "${!#}" = allowed ] && { allowed=1; set -- "${@:1:$#-1}"; }
  local eo en; eo=$(cat "$WORK/$name/old.exit"); en=$(cat "$WORK/$name/new.exit")
  if [ "$eo" != 0 ] || [ "$en" != 0 ]; then
    echo "$name: FAIL (exit old=$eo new=$en; logs in $WORK/$name)"; status=1; return
  fi
  local diffs=0 f
  for f in "$@"; do
    if ! diff <(clean "$WORK/$name/old/$f") <(clean "$WORK/$name/new/$f") > "$WORK/$name/$(basename "$f").diff"; then diffs=$((diffs+1)); fi
  done
  if [ $diffs -eq 0 ]; then echo "$name: IDENTICAL ($*)"
  elif [ -n "$allowed" ]; then echo "$name: DIFFERENT, assess under ADR-0005 decision 7 (diffs in $WORK/$name)"
  else echo "$name: DIFFERENT (diffs in $WORK/$name)"; status=1; fi
}

# --- bcftools consensus: stage-4 portion 2, with its real filtered variants ---------------------
mkdir -p "$WORK/bcftools/in"
cp "$S/4_createConsensus/output_filtered_secondPortion.vcf" "$WORK/bcftools/in/v.vcf"
ref4=$(ls "$S/4_createConsensus"/finalScaffold_15001_*_f.txt | head -1); cp "$ref4" "$WORK/bcftools/in/ref.fa"
"$BASE/bgzip" -c "$WORK/bcftools/in/v.vcf" > "$WORK/bcftools/in/v.vcf.gz" && "$BASE/tabix" -f "$WORK/bcftools/in/v.vcf.gz"
echo "bcftools: $(grep -vc '^#' "$WORK/bcftools/in/v.vcf") variants"
run_both bcftools '"$BIN/bcftools" consensus v.vcf.gz < ref.fa > con.fa'
compare bcftools con.fa

# --- lofreq call-parallel: stage-6 alignment vs the sample's genome -----------------------------
mkdir -p "$WORK/lofreq/in"
cp "$S/6_createConsensus/dedupped.bam" "$S/6_createConsensus/merlin_genome.fasta" "$WORK/lofreq/in/"
"$BASE/samtools" index "$WORK/lofreq/in/dedupped.bam" && "$BASE/samtools" faidx "$WORK/lofreq/in/merlin_genome.fasta"
run_both lofreq '"$BIN/lofreq" call-parallel --pp-threads 4 -q 30 -Q 30 -f merlin_genome.fasta -o snps.vcf dedupped.bam'
compare lofreq snps.vcf

# --- nucmer + show-coords: centre scaffold vs centre reference -----------------------------------
mkdir -p "$WORK/mummer/in"
cp "$REPO/tests/fixtures/scaffold_builder/var/in/query.fasta" "$WORK/mummer/in/q.fasta"
cp "$REPO/data/merlinReference/merlinGenome_190000_200000_f.txt" "$WORK/mummer/in/r.fasta"
run_both mummer '"$BIN/nucmer" r.fasta q.fasta && "$BIN/show-coords" out.delta > out.coords'
compare mummer out.coords

# --- ragout 2.2 vs 2.3: stage-2 assembly vs the HCMV reference, as stage 3 runs it ---------------
mkdir -p "$WORK/ragout/in"
cp "$S/2_spadesAssembly/scaffolds.fasta" "$WORK/ragout/in/scaffolds.fasta"
cp "$REPO/data/merlinReference/hcmv_genome.fasta" "$WORK/ragout/in/"
printf '.references = genome\n.target = scaffolds\n\ngenome.fasta = hcmv_genome.fasta\nscaffolds.fasta = scaffolds.fasta\n' > "$WORK/ragout/in/r.rcp"
run_both ragout '"$BIN/ragout" --overwrite r.rcp'
compare ragout ragout-out/scaffolds_scaffolds.fasta ragout-out/scaffolds_unplaced.fasta allowed

echo "work dir: $WORK"
exit $status
