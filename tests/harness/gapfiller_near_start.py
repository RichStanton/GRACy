"""The real GapFiller on a gap near the genome's ends, and gap_fill's check of them (#384).

Merlin with one 15-N gap, in turn 5 to 1,500 bases from the start and 20 and 40 from the end. GapFiller runs
as the pipeline runs it (`-B bwa`, the library line gap_fill writes) on a slice of testDataset's merlin reads,
the same way as tests/harness/gapfiller_close_blocks.py. For each gap it prints GapFiller's length change,
how far its output matches Merlin from the start, and what gapends.ends_changed makes of it.

Expected (measured on three read slices): 5 to 400 from the start, bases after the gap are lost and the check
rejects the output; at 300 only the 10 bases GapFiller trims are lost, which the check can't see (its blind
spot); at 600 and 1,500 the output is Merlin and passes; near the end the gap is left open or filled right,
and passes. Exit status 1 if any gap differs from that.

Usage (from the repo root, ~1 min):
  src/condaApp/bin/python tests/harness/gapfiller_near_start.py [--pairs 8000] [--skip 8000] [--keep DIR]
"""

import argparse
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
sys.path.insert(0, HERE)
import gapends  # noqa: E402
from gapfiller_close_blocks import READS, REFERENCE, gapfill, read_fasta  # noqa: E402

GAP = 15
# (bases from the start, or negative: from the end), the verdicts expected
NEAR_END = {"right", "passed"}    # filled right, or left open
EXPECTED = [(5, {"rejected"}), (20, {"rejected"}), (40, {"rejected"}), (100, {"rejected"}), (200, {"rejected"}),
            (300, {"blind spot"}), (400, {"rejected"}), (600, {"right"}), (1500, {"right"}),
            (-20, NEAR_END), (-40, NEAR_END)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pairs", type=int, default=8000, help="read pairs used (default 8000)")
    ap.add_argument("--skip", type=int, default=8000, help="pairs skipped first (default 8000)")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--keep", help="work in this folder and keep it")
    args = ap.parse_args()

    work = args.keep or tempfile.mkdtemp(prefix="gapfiller_near_start_")
    os.makedirs(work, exist_ok=True)
    reads = []
    for mate in (1, 2):
        path = os.path.join(work, "r%d.fq" % mate)
        with open(READS % mate) as src, open(path, "w") as out:
            for n, line in enumerate(src):
                if n >= 4 * (args.skip + args.pairs):
                    break
                if n >= 4 * args.skip:
                    out.write(line)
        reads.append(path)

    truth = read_fasta(REFERENCE)
    print("pairs %d (after %d)" % (args.pairs, args.skip))
    print("gap at   length  Merlin to  verdict     check")
    bad = []
    for place, expected in EXPECTED:
        at = place if place > 0 else len(truth) + place - GAP
        given = truth[:at] + "N" * GAP + truth[at + GAP:]
        target = os.path.join(work, "at%d" % place)
        shutil.rmtree(target, ignore_errors=True)
        filled = gapfill(target, given, reads[0], reads[1], args.threads)
        same = 0
        while same < min(len(truth), len(filled)) and truth[same] == filled[same]:
            same += 1
        change = gapends.ends_changed(given, filled)
        if change:
            verdict = "rejected"
        elif filled == truth:
            verdict = "right"
        elif place == 300 and len(filled) == len(truth) - 10 and filled == truth[:290] + truth[300:]:
            verdict = "blind spot"
        else:
            verdict = "passed"
        print("%6d  %+6d  %9d  %-10s  %s" % (place, len(filled) - len(given), same, verdict,
                                            gapends.log_line(change).strip() if change else "passed"))
        if verdict not in expected:
            bad.append((place, verdict, sorted(expected)))
    if not args.keep:
        shutil.rmtree(work)
    if bad:
        print("not as expected (gap, got, expected):", bad)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
