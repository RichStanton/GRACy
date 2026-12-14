# ADR-0011 — A stopped run is resumed by whole stages, from a run record

- **Status:** accepted
- **Date:** 2026-12-14

## Context

`run_pipeline.py` (#234) only wrote to a new or empty folder, so a run killed by a cluster's time limit
started again from nothing (#236). What it left wasn't enough to carry on from: `run_summary.tsv` says which
stages finished, but the warnings, statistics and file paths later steps need were only in memory.

## Decision

- **Whole stages.** `--resume` keeps each sample's stages that finished and runs the rest from their
  beginning. An interrupted assembly starts again.
- **An append-only run record, `run_state.jsonl`**, in the output folder: a line each time the run starts or
  resumes, and one as each stage finishes. A stage with no readable line didn't finish. `run_summary.tsv` and
  the batch summaries are written from it.
- **One GRACy version per run by default.** If the commit or an env lock has changed, `--resume` refuses
  unless `--allow-version-change` is given. The record holds the version that made each stage.
- **The same settings and reads.** A different host index, adapters, genotyping database or assembly template
  is refused, and so are reads whose size has changed. Threads and memory may change (ADR-0010).
- **The earlier attempt's files are deleted by exact name**, just before the stage runs again
  (`fullpipeline.stage_files`).
- **One run at a time in a folder**, by an `flock` on `.run.lock`.

## Why

- **Whole stages:** assembly's steps hand each other files whose completeness nothing checks. Resuming inside
  one could build a genome from half a file, with no sign of it. The cost is at most one stage.
- **A record of its own, not the results folders:** a killed tool leaves files that look finished.
- **Append-only:** a kill can only damage the last line, and the failures stay in it.
- **Refusing a version change:** samples in one table would have been made by different tools, unnoticed.
- **Exact names:** clearing `s1*` would take `s10`'s results (cf. #287).
- **`flock`, not a file holding a process id:** the system releases it however the process dies, so no stale
  lock has to be deleted by hand after a kill.
- **Alternative:** Snakemake or Nextflow. They resume by file, but would replace the pipelines' own
  failure handling (ADR-0004, ADR-0007), and add a dependency, for one feature.

## Consequences

- A stage that starts to write a new file in a folder samples share must add it to `stage_files`. The smoke
  test (`smoke_pipeline.sh`) fails on a file that isn't there.
- Runs from before this record can't be resumed.
- Reads are compared by size only: one replaced by a file of the same size isn't noticed. Modification times
  change when files are copied.
- If only GRACy's process is killed, a tool it started may still be running after the lock is free. Some shared
  filesystems lock only within a node. The manual says to check the old job has ended.
