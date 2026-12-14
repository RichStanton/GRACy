# 11. Running the whole pipeline

*Still to be written ([#275](https://github.com/RichStanton/GRACy/issues/275)).* This chapter will cover running a folder of reads through filtering, assembly, genotyping, annotation and SNP calling in one command, and resuming a run.

Until then, this is what the README said about it.

`src/scripts/run_pipeline.py` runs a folder of FASTQ pairs through reads filtering, assembly,
genotyping, annotation and SNP calling, sample by sample, without opening a window. It is meant for
HPC and scripted runs.

```bash
src/condaApp/bin/python src/scripts/run_pipeline.py --reads raw/ --out results/ \
    --host-index /ref/GRCh38/GRCh38 --threads 16 --memory-gb 32
```

- `--reads`: a folder of uncompressed FASTQ pairs (`<sample>_1.fastq`/`_2.fastq`, or
  `<sample>_R1_001.fastq`/`_R2_001.fastq`; `.fq` works too). Each pair is a sample.
- `--out`: the output folder. It must be new or empty, unless you are [resuming a run](#resuming-a-run).
- `--host-index <prefix>` gives the host genome's bowtie2 index, to remove host reads. Give
  `--no-host-removal` to keep the host reads instead. One of the two is required.
- `--threads` (default 8) applies to every stage. `--memory-gb` (default 16, at least 4) is
  assembly's memory limit, which [doesn't cover every step](06-de-novo-assembly.md#threads-and-memory).
- Optional: `--adapter1` and `--adapter2` (by default trim_galore detects the adapters). Give both or
  neither, each of at least 6 bases; if they are the same, give it twice.
- Optional: `--assembly-template <conf>` (the assembly settings; by default the bundled
  `src/scripts/assembly/assembly.conf`), and `--genotyping-db <file>`.

The full run uses each window's usual settings:
- **Reads filtering:** trimming, deduplication and the Merlin alignment on, renaming off.
- **Assembly:** the deduplicated reads assemble, and the reads before deduplication fill the gaps.
- **Genotyping:** the reads before deduplication, minimum reads 10, minimum genotype share 0.01.
- **Annotation:** the assembled genome.
- **SNP calling:** the reads mapped back to the sample's own genome, with its annotation, at base
  quality 30, with deduplication. These are the sample's minor variants.

Every input is checked before anything runs. If any check fails, the problems are listed and nothing is
written. Outputs:

```
results/run_settings.txt      every value used, the GRACy commit, the conda env locks, the command line
results/run_summary.tsv       one row for each stage a sample has finished: ok, warnings, FAILED or skipped
results/run_state.jsonl       GRACy's own record of the run, which --resume needs: don't edit or delete it
results/1_readsFiltering/  2_assembly/  3_genotyping/  4_annotation/  5_snpCalling/<sample>/
```

Each stage folder holds what that stage's window would have written, including its
`batch_summary.txt`. A sample that fails a stage skips only the stages that need it: genotyping
still runs after a failed assembly, for example. The other samples carry on.

A sample with no HCMV reads, such as a negative control, gets a warning from reads filtering, and its other
stages are listed as `skipped (no reads match HCMV)`. If filtering leaves no reads at all, they are
`skipped (no reads left after filtering)`.

The exit code is 0 if every sample completed every stage (warnings allowed), not counting those two kinds
of skipped stage, and 1 otherwise. ENA submission isn't part of the run:
it publishes data, so it stays a deliberate step.

## Resuming a run

If a run was stopped, by a cluster's time limit for example, or some samples failed, give the same command
again with `--resume`:

```bash
src/condaApp/bin/python src/scripts/run_pipeline.py --reads raw/ --out results/ \
    --host-index /ref/GRCh38/GRCh38 --threads 16 --memory-gb 32 --resume
```

**First check that the old job has really ended.** GRACy refuses to start if another run is using the folder.
But some shared filesystems don't show it a run on another node, and a tool can outlive the GRACy that
started it.

GRACy prints what it kept and what is left, then carries on:

- Stages that finished are kept, with or without warnings.
- Stages that never finished run first. Those that failed run again after them, with the stages that were
  waiting for them.
- A stage always runs from its beginning, so an assembly that was stopped halfway starts again. What the
  earlier attempt left for that sample and stage is deleted first.
- If you add samples to the reads folder, they run too.

The summaries and the exit code cover the whole run. With `--resume`, a new or empty folder starts a new run,
and a finished run only prints its summary. So a job script can always include it.

### When it refuses

It says why, and changes nothing, if:

- **A setting is different**: the host index or `--no-host-removal`, the adapters, the genotyping database
  or the assembly template. Only `--threads` and `--memory-gb` can change. To use other settings, start a new
  run in a new folder.
- **A kept sample's reads have changed size**, or the reads of a sample that still needs filtering are gone.
  After a sample's filtering, its raw reads are no longer needed.
- **GRACy has been updated since.** The samples wouldn't all be made by the same version. Go back to the
  version it names, or add `--allow-version-change` to accept that. `run_settings.txt` lists the version used
  each time.
- **The folder has no record of a run**: it was made by a GRACy from before `--resume`, or isn't a run's.

If you deleted a result that a remaining stage needs, the stage that makes it runs again. GRACy doesn't notice
other deleted results.
