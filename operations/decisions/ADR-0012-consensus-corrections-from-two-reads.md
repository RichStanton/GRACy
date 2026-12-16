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

Measured again on the built change (2026-12-16), each sample assembled in full on `master` and on the branch:
six thinned simulated samples 108 wrong bases to 10 (outside `merlinVar`'s repeats), none made wrong; the
mix 7 bases matching neither strain to 0, switches 1,022 to 1,020; `merlin` at 39- and 121-fold unchanged
(byte-identical at 121); five clinical samples at about 25-fold 165 to 49, none made wrong.

## Consequences

- Full-depth samples barely move: `merlin` is byte-identical; `merlinVar` changes at 45 bases, all in its
  terminal repeats. The coverage-gap and missing-end goldens gain 1 and 2 corrected bases. All re-recorded in
  #321's PR.
- Two reads can now fill bases inside a block of `N` that a gap left. Stage 6's GapFiller then sees two
  shorter blocks and may re-size them (in one thinned sample the gap came out 3 bases shorter than the
  reference). The gap is still reported, and its length was a guess before.
- SNP calling had the same fault: lofreq leaves out the pairs bowtie2 calls improper. It aligns with
  `alignment.PILEUP_PAIRS` too (#344); its measurements are in the addendum below.
- Bases with 1 read are still not corrected, and #297's low-coverage list remains the way to find them.

## Addendum: SNP calling (#344, 2026-12-15)

SNP calling's bowtie2 runs with `--end-to-end` and `alignment.PILEUP_PAIRS` (PR #375), so lofreq counts pairs up
to 1,000 bases apart and pairs whose reads run past each other. With bowtie2's defaults it left out about half
the pairs. The SNP-calling thresholds are unchanged; only the reads they see change.

Measured as the module runs, `master` run with the options taken out (it reproduced chapter 8's numbers exactly):

| Test data | Before | After |
|---|---|---|
| Median usable reads, full `merlinVar` | 58 | 114 |
| Every 4th pair (32-fold): known SNPs found, of 3,893 | 3,761 | 3,893 |
| Every 8th pair (16-fold) | 1,068 | 3,671 |
| 5% mixture: known SNPs found | 1,621 | 3,093 |
| 2% / 1% mixture | 291 / 66 | 767 / 121 |
| Time, 1 / 8 threads | 52 s / 26 s | 58 s / 30 s |

- No mixture gave a false SNP. The goldens kept all 3,893 known SNPs and gained 3 calls, all in the repeats.
- In five clinical samples (A, B, F, G, H), 100,000 virus pairs each, judged against each sample's own
  genome: calls rose in four and held in one. A lost 2 of 120 calls and F 9 of 281. At those 11 sites the SNP
  reads are the same as before; a few more reference reads took the borderline calls under lofreq's
  threshold. The maintainer accepted these losses.
