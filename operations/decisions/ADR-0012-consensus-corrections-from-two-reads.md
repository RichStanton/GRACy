# ADR-0012 — A consensus correction needs 2 reads; pairs up to 1,000 bases apart count

- **Status:** accepted
- **Date:** 2026-12-15 (#321)

## Context

Assembly corrects its draft genome in stages 4 and 6 (`consensusPortion`, then a last round on the whole
genome): the cleaned reads are aligned with bowtie2, `samtools mpileup` counts them, `varscan mpileup2cns`
calls the changes, and `varscanFilter.py` keeps a change only where more reads show the new base than the
current one. In thin samples that left bases that almost all their reads contradict (#321, found for #297):
2 wrong bases at 19-fold and 46 at 10-fold in `merlin`, 12 of them under 10 or more reads.

Two limits stopped the corrections, and neither was chosen:

1. **varscan's defaults.** `--min-coverage` is 8, and its p-value behaves as 0.01 (its help says 0.99), which
   needs about 5 agreeing reads whatever `--min-coverage` is. Lowering `--min-coverage` alone fixed little.
2. **mpileup leaves out pairs bowtie2 calls improper**, and bowtie2's defaults call two kinds improper: pairs
   over 500 bases apart (`-X 500`), and pairs whose reads run past each other, common with short fragments
   after trimming. The share of mapped pairs mpileup could use: simulated 63%; clinical samples 28% to 83%.

## Decision

- **A single-base correction needs 2 reads for it and more for it than against:** varscan runs with
  `--p-value 1 --min-coverage 2`, and `varscanFilter.py` keeps its "more reads for the new base" rule.
- **Insertions and deletions keep today's evidence:** `varscanFilter.py` drops one with fewer than 8 reads of
  good quality (varscan's `DP`) or a p-value above 0.01.
- **The correction alignments use bowtie2 `-X 1000 --dovetail`** (`alignment.PILEUP_PAIRS`): each portion's,
  and the last round's. Scaffolding's and stage 6's insert-size alignments, and the low-coverage count (#297),
  are unchanged.
- **The last round still applies only insertions and deletions** (`-g 1`), with varscan's defaults.

## Why

Measured in grilling (2026-12-14) on six thinned simulated samples and five clinical samples thinned to about
25-fold, each assembled and stage 6 rerun with each setting; real samples judged against all their reads (a
base is wrong where at least 70% of 20 or more reads show another):

| Samples | Today | varscan change only | + `-X 1000` | + `--dovetail` |
|---|---|---|---|---|
| 6 simulated, thinned | 119 | 33 | 7 | 7 |
| 5 clinical, about 25-fold | 199 | 70 | 63 | 52 |

No single-base change made a right base wrong in any sample. With `-X 1000 --dovetail`, 99-100% of mapped
pairs count. Those left in the simulated samples are all in #297's low-coverage list.

- **Why not loosen insertions and deletions too:** full-depth `merlin` then gained 11 false bases at its 3'
  end, from an insertion backed by 4 of 14 reads. The filter's limits are the ones varscan's defaults applied,
  so that varscan can be asked for less on single bases: on 10 pileups, thin to full depth, the new varscan
  options with the filter keep exactly the insertions and deletions today's do (the raw depth, `SDP`, would
  have let 4 more through).
- **Why not mpileup `-A`** (count improper pairs too): it counts pairs that are improper because one read is
  misplaced. Fixing bowtie2's idea of a proper pair keeps those out.
- **Why not single-base changes in the last round:** it fixed 1 more base in one sample, and changed 33 more in
  `merlinVar`'s terminal repeats.
- **Mixed samples:** a lower limit could switch bases between strains. In a 50:50 mix of `merlin` and
  `merlinVar`, bases matching neither went from 6 to 1, with no sign of more switching.

## Consequences

- Full-depth samples barely move: `merlin` is byte-identical; `merlinVar` changes in its terminal repeats.
  Goldens that move are re-recorded in #321's PR, each change listed.
- SNP calling aligns the same way and leaves out the same pairs (#344). It uses `alignment.PILEUP_PAIRS` too,
  and records its own measurements here as an addendum.
- Bases with 1 read are still not corrected, and #297's low-coverage list remains the way to find them.
