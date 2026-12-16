"""The real GapFiller on N blocks close together, as given and merged (#383).

Merlin with, at each of 60 sites, a 5-N block and an 8-N block 1 to 60 bases apart. GapFiller runs as the
pipeline runs it (`-B bwa`, the library line gap_fill writes) on a slice of testDataset's merlin reads,
once on the genome as given and once after nblocks.merge_close. Each site is judged against Merlin:

  right  the stretch is Merlin's
  open   left open, the bases either side of its N are Merlin's, and no sequence lost or repeated
  overlap  one N between two extensions that overlap but weren't joined, so a few bases appear twice:
         GapFiller's own fault with any gap ("remaining=1"), not close blocks
  wrong  anything else: bases lost, repeated or changed
  lost   GapFiller mangled the sequence around it so far that its flanks weren't found

Usage (from the repo root, ~1 min a run):
  src/condaApp/bin/python tests/harness/gapfiller_close_blocks.py [--pairs 8000] [--skip 8000] [--keep DIR]
Exit status 1 if any merged site is wrong or lost.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
import nblocks  # noqa: E402

GAPFILLER = os.path.join(REPO, "src", "scripts", "assembly", "utils", "GapFiller")
REFERENCE = os.path.join(REPO, "data", "merlinReference", "hcmv_genome.fasta")
READS = os.path.join(REPO, "testDataset", "reads", "merlin_%d.fastq")
TOOLS = os.path.join(REPO, "src", "condaCurrent", "bin")
SPACINGS = range(1, 61)
FIRST_SITE, STEP = 12000, 3500
LEFT, RIGHT = 5, 8          # N in each block
FLANK = 60                  # bases looked for either side, outside GapFiller's 10-base trim


def read_fasta(path):
    with open(path) as fh:
        return "".join(line.strip() for line in fh if not line.startswith(">")).upper()


def sites():
    return [(FIRST_SITE + i * STEP, k) for i, k in enumerate(SPACINGS)]


def with_blocks(seq):
    out = list(seq)
    for pos, k in sites():
        for i in list(range(LEFT)) + list(range(LEFT + k, LEFT + k + RIGHT)):
            out[pos + i] = "N"
    return "".join(out)


def judge(truth, got):
    """Each site's (spacing, verdict, length change)."""
    results = []
    for pos, k in sites():
        span = LEFT + k + RIGHT
        lo, hi = pos - 40 - FLANK, pos + span + 40
        left, right = truth[lo:lo + FLANK], truth[hi:hi + FLANK]
        i = got.find(left)
        j = got.find(right, i) if i >= 0 else -1
        if i < 0 or j < 0 or j - i > 5000:
            results.append((k, "lost", None))
            continue
        stretch, want = got[i:j], truth[lo:hi]
        change = len(stretch) - len(want)
        if stretch == want:
            verdict = "right"
        elif "N" in stretch:
            before, after = stretch[:stretch.index("N")], stretch[stretch.rindex("N") + 1:]
            sides = want.startswith(before) and want.endswith(after)
            if sides and len(before) + len(after) <= len(want):
                verdict = "open"
            elif sides and stretch.count("N") == 1:
                verdict = "overlap"
            else:
                verdict = "wrong"
        else:
            verdict = "wrong"
        results.append((k, verdict, change))
    return results


def gapfill(workdir, genome, r1, r2, threads):
    os.makedirs(workdir)
    with open(os.path.join(workdir, "g.fasta"), "w") as fh:
        fh.write(">g\n" + genome + "\n")
    with open(os.path.join(workdir, "lib.txt"), "w") as fh:
        fh.write("lib1 bwa %s %s 350 0.25 FR" % (r1, r2))
    env = dict(os.environ, PATH=TOOLS + os.pathsep + os.environ["PATH"])
    with open(os.path.join(workdir, "gapfiller.log"), "w") as log:
        subprocess.run(["perl", GAPFILLER, "-B", os.path.join(TOOLS, "bwa"), "-l", "lib.txt", "-s", "g.fasta",
                        "-T", str(threads)], cwd=workdir, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
    return read_fasta(os.path.join(workdir, "standard_output", "standard_output.gapfilled.final.fa"))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pairs", type=int, default=8000, help="read pairs used (default 8000)")
    ap.add_argument("--skip", type=int, default=8000, help="pairs skipped first (default 8000)")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--keep", help="work in this folder and keep it")
    args = ap.parse_args()

    work = args.keep or tempfile.mkdtemp(prefix="gapfiller_close_")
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
    given = with_blocks(truth)
    merged = nblocks.merge_close(given)[0]
    runs = {}
    for name, genome in (("given", given), ("merged", merged)):
        target = os.path.join(work, name)
        shutil.rmtree(target, ignore_errors=True)
        runs[name] = judge(truth, gapfill(target, genome, reads[0], reads[1], args.threads))

    print("pairs %d (after %d)" % (args.pairs, args.skip))
    print("apart  given          merged")
    for (k, v1, c1), (_, v2, c2) in zip(runs["given"], runs["merged"]):
        fmt = lambda v, c: "%-6s %+4s" % (v, "" if c is None else c)
        print("%5d  %s    %s" % (k, fmt(v1, c1), fmt(v2, c2)))
    for name in ("given", "merged"):
        counts = {}
        for _, v, _ in runs[name]:
            counts[v] = counts.get(v, 0) + 1
        print(name, counts)
    if not args.keep:
        shutil.rmtree(work)
    bad = [k for k, v, _ in runs["merged"] if v in ("wrong", "lost")]
    if bad:
        print("merged sites wrong or lost at spacings:", bad)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
