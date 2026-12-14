# ADR-0010 — Assembly's memory setting is a limit; jellyfish starts small

- **Status:** accepted
- **Date:** 2026-12-13
- **Supersedes:** [ADR-0003](ADR-0003-keep-jellyfish-1g-require-ram.md)

## Context

The assembly window asked for "Available memory (Gb)", but only `normalize-by-median.py` got it, and that
reserved all of it. SPAdes took whatever the computer had, with 16 threads whatever was chosen, and stage 6's
`jellyfish -s 1G` (ADR-0003) reserved nearly 9 GB. So a job on a shared machine could use more than it was
given, and a run that picked 8 GB peaked at 8.7 (#298).

ADR-0003 kept `-s 1G` because a smaller table "could overflow on deep or mixed-infection datasets". It
can't: `-s` is only the starting size, and jellyfish doubles the table as it fills. `-s 1M` and `-s 100M`
give the same counts as `-s 1G`, and genotyping's jellyfish was changed the same way in #149.

## Decision

- **The threads setting reaches every assembly step that has one.** No step has a fixed count.
- **The memory setting is a limit, not a reservation.** SPAdes gets it as `-m`, with at most 4 threads per
  GB. `normalize-by-median.py -M` gets the lower of the setting and 4 GB.
- **jellyfish starts at `-s 10M`.**
- **The lowest limit is 4 GB.** The window offers 4, 8, 16 and 32 and starts at 8; `--memory-gb` refuses less.
- **A SPAdes run that fails is reported**, and says if it ran out of memory. Nothing is retried with a higher
  limit.

`utils/assemblylimits.py` holds the numbers and the report.

## Why

- **The genome doesn't depend on either setting.** SPAdes gives the same scaffolds, byte for byte, with 4 or
  16 threads and with limits of 1 to 9 GB.
- **4 threads per GB:** each SPAdes thread has its own buffers, and with more they don't fit: 8 threads in
  1 GB and 16 in 2 fail at once. 4 in 1, 8 in 2 and 16 in 3 run.
- **4 GB for normalisation:** it reserves all it is given, and gave the same reads from 1, 2 and 3 GB.
- **No automatic retry:** going over the limit the user set is what this decision prevents.
- **Alternative:** renaming the setting to say it was only for one step. Honest, but no use on a cluster.

## Consequences

- The setting doesn't cap the whole run. The aligners, BLAST, picard and jellyfish have no limit. Nor does
  stage 1's `mergeQualFilteredMates.py`, which holds every read in memory: on a large sample it is now the
  peak.
- Measured (2026-12-13; memory summed over all the run's processes):

  | Sample | Threads, limit | Peak | SPAdes' peak | SPAdes runs failed |
  |---|---|---|---|---|
  | `merlin` | 1, 4 GB | 4.1 GB (normalisation) | 0.5 GB | 0 of 10 |
  | `merlin` | 4, 8 GB | 4.1 GB (normalisation) | 0.5 GB | 0 of 10 |
  | `merlin` | 16, 16 GB | 4.1 GB (normalisation) | 0.6 GB | 0 of 10 |
  | a clinical sample, 1.4 million pairs of 300 bases, before | 8, 8 GB | 9.2 GB (jellyfish) | 4.1 GB | 4 of 10, not reported |
  | the same, after | 8, 8 GB | 8.9 GB (stage 1) | 3.7 GB | 4 of 10 |
  | the same, after | 8, 4 GB | 8.9 GB (stage 1) | 1.9 GB | 8 of 10 |

  `merlin`'s three genomes match the golden, and the clinical sample's three are identical.

## Addendum — 2026-12-14: stage 1 no longer holds the reads (#323)

`mergeQualFilteredMates.py` now holds only read names and positions, and its paired files are byte-identical
to before. The clinical sample above, with 8 threads and 8 GB, now peaks at 4.1 GB (normalisation) instead of
8.9, with SPAdes still at 3.7 GB, the same four SPAdes runs failing and the same genome. The decision stands:
the setting still limits only SPAdes and normalisation.
