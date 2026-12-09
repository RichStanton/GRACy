#!/usr/bin/env python
"""make_coverage_gap_fixture.py — build the name lists for the coverage-gap smoke test (#58).

The coverage-gap mode of tests/harness/smoke_assembly.py needs a sample with two deliberate
gaps (glossary: *gap*). It gets them by leaving read pairs out of testDataset's reads:

- window A (Merlin 60,001-61,000): pairs removed from the assembly reads (merlin_*) only, so the
  fill reads (merlinVar_*) still cover it and stage 5 should close it;
- window B (Merlin 120,001-121,000): pairs removed from both, so it must be left open.

The missing-end mode (#116) uses those lists plus a third: window C (Merlin 1,501-2,500), removed
from the assembly reads only and listed on its own, so the coverage-gap lists (and golden) don't
change. No assembled sequence reaches past C, so the genome gets a 5' missing end.

A pair is removed when its fragment (leftmost mate start to rightmost mate end) overlaps a
window, or, if the mates don't sit as one fragment, when either mate's alignment overlaps it.
Pairs bowtie2 can't place at all are kept. This script aligns each read set to Merlin once and
writes the sorted names (without /1 or /2) to tests/fixtures/coverage_gap/; the harness filters
the FASTQs by name at run time, so no aligner runs at test time and nothing large is committed.

Usage (needs the bundled toolchain; ~1 min):
    src/condaApp/bin/python tests/harness/make_coverage_gap_fixture.py [--threads N]
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
READS_DIR = REPO / "testDataset" / "reads"
INDEX = REPO / "data" / "merlinReference" / "hcmv"
OUT_DIR = REPO / "tests" / "fixtures" / "coverage_gap"
BOWTIE2 = REPO / "src" / "condaCurrent" / "bin" / "bowtie2"   # #195

# 1-based, inclusive, Merlin coordinates (decisions on #58)
WINDOW_A = (60001, 61000)
WINDOW_B = (120001, 121000)
WINDOW_C = (1501, 2500)      # the missing-end mode's extra window (#116)
# read set -> (file prefix, windows removed from it)
REMOVALS = {
    "merlin": ("merlin", (WINDOW_A, WINDOW_B)),        # assembly reads
    "merlinVar": ("merlinVar", (WINDOW_B,)),            # fill reads
    "merlin_missing_end": ("merlin", (WINDOW_C,)),      # assembly reads, --missing-end only
}
MAX_FRAGMENT = 2000      # mates further apart than this aren't treated as one fragment

_CIGAR_REF_OPS = set("MDN=X")


def ref_length(cigar):
    """Reference bases a CIGAR string covers."""
    total, num = 0, ""
    for ch in cigar:
        if ch.isdigit():
            num += ch
        else:
            if ch in _CIGAR_REF_OPS:
                total += int(num)
            num = ""
    return total


def overlaps(span, window):
    """Do two 1-based inclusive intervals share a base?"""
    return span[0] <= window[1] and window[0] <= span[1]


def pair_spans(mates):
    """Spans to test for one pair: [(start, end)] (1-based, inclusive) from its mapped mates.

    `mates` holds (ref, start, end) for each mapped mate. Two mates on the same reference within
    MAX_FRAGMENT give one fragment span; otherwise each mate's own span.
    """
    if len(mates) == 2 and mates[0][0] == mates[1][0]:
        start = min(m[1] for m in mates)
        end = max(m[2] for m in mates)
        if end - start + 1 <= MAX_FRAGMENT:
            return [(start, end)]
    return [(m[1], m[2]) for m in mates]


def pairs_to_remove(sam_lines, windows):
    """Names of the pairs (from SAM lines) whose spans overlap any window."""
    mapped = {}
    for line in sam_lines:
        if line.startswith("@"):
            continue
        f = line.split("\t")
        name, flag = f[0], int(f[1])
        if flag & 0x900:         # secondary / supplementary
            continue
        mapped.setdefault(name, [])
        if flag & 0x4:
            continue
        start = int(f[3])
        mapped[name].append((f[2], start, start + ref_length(f[5]) - 1))
    remove = set()
    for name, mates in mapped.items():
        if any(overlaps(span, w) for span in pair_spans(mates) for w in windows):
            remove.add(name)
    return sorted(remove)


def align(prefix, threads):
    cmd = [str(BOWTIE2), "-x", str(INDEX), "-1", str(READS_DIR / (prefix + "_1.fastq")),
           "-2", str(READS_DIR / (prefix + "_2.fastq")), "-p", str(threads), "--reorder"]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    if proc.returncode != 0:
        sys.exit("bowtie2 failed on %s:\n%s" % (prefix, proc.stderr))
    return proc.stdout.splitlines()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args(argv)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for label, (prefix, windows) in REMOVALS.items():
        names = pairs_to_remove(align(prefix, args.threads), windows)
        out = OUT_DIR / (label + "_remove.txt")
        out.write_text("".join(n + "\n" for n in names))
        print("%s: %d pairs removed (windows %s) -> %s" % (label, len(names), list(windows), out.relative_to(REPO)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
