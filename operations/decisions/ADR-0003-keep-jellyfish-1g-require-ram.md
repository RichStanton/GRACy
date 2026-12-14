# ADR-0003 — Keep jellyfish `-s 1G`; require ~10 GB of memory to run an assembly

- **Status:** superseded by [ADR-0010](ADR-0010-assembly-memory-is-a-limit.md) (2026-12-13; #298)
- **Date:** 2026-11-28

## Context

At the end of assembly, `src/scripts/assembly/utils/varscanFilter.py` validates indels by counting
every 50-mer in the reads with jellyfish (`jellyfish count -m 50 -s 1G -t 8 -C`), called only from
the final consensus step (`assemblyQt.py`, the `-g 1` call). `-s` is the hash-table size, and jellyfish
reserves it up front: `-s 1G` at `-m 50` is roughly 10 GB, whatever the dataset.

On the WSL2 dev box (8 GB cap) this was killed by the out-of-memory killer in stage 6, which the
2026-07-25 journal first put down to a generic "WSL2 wall". An uncommitted edit to `-s 200M` let a
run complete. That edit was later lost from the working tree and never committed.

## Decision

Keep upstream's `-s 1G` unchanged. Running an assembly requires about **10 GB of memory (RAM plus
swap)**, and the WSL2 dev box is given more memory instead.

## Why

- **No change to upstream behaviour.** `1G` is what the original authors run on HPC nodes, where
  memory is plentiful. A fixed smaller value (`200M`) could overflow on deep or mixed-infection
  datasets, with many more distinct k-mers than the synthetic `testDataset/`.
- **Measured, not guessed.** With 9.7 GB RAM + 10 GB swap (2026-11-28), five full smoke runs all
  completed. Peak resident memory was **8.6–9.1 GB** (`/usr/bin/time -v`), and jellyfish wrote a single
  35 MB `kmerCount.jf` with no overflow files.
- **Alternatives considered:** a fixed `-s 200M` (loses headroom on real data); sizing `-s` from the
  read count, or making it a setting (better, but a behaviour change with no current need). Either
  can be revisited as its own issue if users on smaller machines need it.

## Consequences

- Machines with less than about 10 GB of RAM plus swap will be killed in stage 6. The README
  `Requirements` section says so.
- WSL2 users need `memory=` (and/or `swap=`) raised in `%UserProfile%\.wslconfig`, then `wsl --shutdown`.
- The #11 golden fingerprint (`tests/expected/smoke_assembly.fingerprint`) was produced with
  `-s 1G`, so it matches the code as shipped.
