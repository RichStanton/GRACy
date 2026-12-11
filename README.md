# GRACy — Genome Reconstruction and Annotation of Cytomegalovirus

GRACy is a desktop GUI pipeline for end-to-end HCMV (Human Cytomegalovirus) genome assembly and analysis. It provides a point-and-click interface wrapping ~25 bioinformatics command-line tools, targeting wet-lab scientists who are not command-line proficient.

This is a fork of the [original GRACy by salvocamiolo](https://github.com/salvocamiolo/GRACy) with bugfixes and updates.

---

## Requirements

- Linux (x86_64)
- ~10 GB disk space for conda environments
- ~10 GB of memory (RAM plus swap) to run an assembly; the final consensus step's k-mer count
  reserves about 10 GB. On WSL2, raise `memory=`/`swap=` in `.wslconfig` if needed.
  ([ADR-0003](operations/decisions/ADR-0003-keep-jellyfish-1g-require-ram.md))
- Internet connection for the initial install

---

## Installation

```bash
bash install.sh
```

Run it from the folder GRACy will live in. **Its path must not contain whitespace or any of `"`
`'` `\` `$` `` ` ``** (conda can't install into such a path); `install.sh` checks this first and
stops without changing anything. The folder is fixed at install time: moving it afterwards breaks
the install.

This runs once. It installs Miniforge (`src/miniforge/`) and GRACy's Conda environments from the exact lists in `envs/`: `src/condaApp/` (GRACy's own Python), `src/condaCurrent/` (the tools already upgraded to a current version), `src/condaTools/` (the other bioinformatics tools), and `src/condaSpades/` and `src/condaLegacy/` for tools that need their own. It downloads a few GB. Re-running it on an existing install brings each environment up to date with `envs/`, after a `git pull` that changes them; an old `src/conda/` from before December 2026 is no longer used and can be deleted once the new ones are in. It also adds any env that is missing. After installation, `GRACy.py` is updated with the correct paths for your system. If your own conda configuration (e.g. `~/.condarc`, which GRACy's installer before December 2026 wrote) lists Anaconda's `defaults` channel, `install.sh` points it out and says how to remove it; it never changes the file.

---

## Running

```bash
./GRACy.py
```

This opens the main launcher window with six module buttons.

### High-DPI displays

GRACy's windows scale with your desktop's display scaling (for example 150% in your Linux display
settings). Text and boxes grow together, so nothing is cut off. If the size still isn't right, such
as on a high-DPI screen left at 100%, or in a virtual machine, set the scale yourself with
`GRACY_SCALE`:

```bash
GRACY_SCALE=1.5 ./GRACy.py
```

Any positive number works: `2` doubles everything, and `0.8` makes it smaller. The setting covers
the launcher and every module it opens. One scale applies to the whole screen, so on a setup with
two monitors at different scalings, pick the one that suits the monitor you use GRACy on.

---

## Pipeline Modules

Run modules in order, or independently as needed. Each module is a separate window.

| # | Module | Input | Output |
|---|--------|-------|--------|
| 1 | **Reads Filtering** | Raw paired-end FASTQ (R1, R2) | Quality-filtered FASTQ |
| 2 | **Assembly** | Filtered FASTQ + `.conf` config file | `*_genome.fasta`, BAM, VCF |
| 3 | **Genotyping** | Paired-end FASTQ | Strain identity report |
| 4 | **SNP Calling** | FASTQ + assembled FASTA | Filtered VCF, SNP table, heatmap |
| 5 | **Annotation** | Assembled FASTA | GFF3 annotation file |
| 6 | **DB Submission** | FASTA + GFF3 + metadata | ENA submission package |

### Run everything in one command

`src/scripts/run_pipeline.py` runs a folder of FASTQ pairs through reads filtering, assembly,
genotyping, annotation and SNP calling, sample by sample, without opening a window. It is meant for
HPC and scripted runs.

```bash
src/condaApp/bin/python src/scripts/run_pipeline.py --reads raw/ --out results/ \
    --host-index /ref/GRCh38/GRCh38 --threads 16 --memory-gb 32
```

- `--reads`: a folder of uncompressed FASTQ pairs (`<sample>_1.fastq`/`_2.fastq`, or
  `<sample>_R1_001.fastq`/`_R2_001.fastq`; `.fq` works too). Each pair is a sample.
- `--out`: the output folder. It must be new or empty: a run never overwrites anything.
- `--host-index <prefix>` gives the host genome's bowtie2 index, to remove host reads. Give
  `--no-host-removal` to keep the host reads instead. One of the two is required.
- `--threads` (default 8) applies to every stage. `--memory-gb` (default 16) applies to assembly.
- Optional: `--adapter1`/`--adapter2` (by default trim_galore detects the adapters),
  `--assembly-template <conf>` (the assembly settings; by default the bundled
  `src/scripts/assembly/assembly.conf`), and `--genotyping-db <file>`.

The full run uses each window's usual settings:
- **Reads filtering:** trimming, deduplication and the Merlin alignment on, renaming off.
- **Assembly:** the deduplicated reads assemble, and the reads before deduplication fill the gaps.
- **Genotyping:** the reads before deduplication, minimum reads 10, threshold 0.02.
- **Annotation:** the assembled genome.
- **SNP calling:** the reads mapped back to the sample's own genome, with its annotation, at base
  quality 30, with deduplication. These are the sample's minor variants.

Every input is checked before anything runs. If any check fails, the problems are listed and nothing is
written. Outputs:

```
results/run_settings.txt      every value used, the GRACy commit, the conda env locks, the command line
results/run_summary.tsv       one row as each sample finishes each stage: ok, warnings, FAILED or skipped
results/1_readsFiltering/  2_assembly/  3_genotyping/  4_annotation/  5_snpCalling/<sample>/
```

Each stage folder holds what that stage's window would have written, including its
`batch_summary.txt`. A sample that fails a stage skips only the stages that need it: genotyping
still runs after a failed assembly, for example. The other samples carry on. The exit code is 0 if every
sample completed every stage (warnings allowed), and 1 otherwise. ENA submission isn't part of the run:
it publishes data, so it stays a deliberate step.

### Assembly config file

Module 2 reads one `.conf` file per sample. Use `data/assembly.conf` as a template. Each line is a
key and its value, separated by a tab or spaces; lines can be in any order, and `#` lines are comments.

```
Project_name            sample1
Read1_toAssemble        /data/sample1_1.fastq
Read2_toAssemble        /data/sample1_2.fastq
Read1_toFill            /data/sample1_1.fastq
Read2_toFill            /data/sample1_2.fastq
Reads_quality_filter    yes
minQualMean             28
trimLeft                7
trimQualRight           28
trimQualWindow          30
trimQualStep            5
minLen                  50
Denovo_assembly         yes
Scaffolding             yes
First_Consensus_call    yes
Refine_assembly         yes
Second_consensus_call   yes
```

- `Project_name` names the sample folder: no spaces or `/`.
- Switches take `yes` or `no`, in any capitals.
- `minQualMean` is a whole number; `trimLeft` to `minLen` are whole numbers, or `no` to skip that trim.
  All six may be left out when `Reads_quality_filter` is `no`.
- `Read1_toFill`/`Read2_toFill` (the reads stage 5 fills gaps with; often the same files) come as a
  pair, and may be left out when `Refine_assembly` is `no`.
- A relative read path is taken from the conf file's own folder.
- Every selected conf is checked before anything runs. If any has a problem (a missing or misspelt
  key, a bad value, a read file that doesn't exist), GRACy lists every problem and runs nothing.

### Creating the confs from read files

Instead of writing each conf by hand, press **Create samples from reads…** in the assembly window.
It makes one conf per read pair:

- **Assembly reads:** select both mates of every sample. Each pair becomes a sample named after its
  prefix, with reads filtering's codes (`_nh`, `_tr`, `_dd`) removed: `S12_nh_tr_dd_1.fastq` gives
  `S12`. A lab's own suffix stays (`S1_rep2_nh_tr` gives `S1_rep2`). Gzipped reads aren't taken:
  decompress them first.
- **Fill reads (optional):** matched to the assembly reads by name. A fill pair matches when the
  names are equal or one is the other plus `_something` (`S12` with `S12_nh_tr`, `sample134` with
  `sample134_original`); the longest shared name wins. With none selected, a `_dd` pair's fill reads
  are its sibling without `_dd` in the same folder (`S12_nh_tr` for `S12_nh_tr_dd`), and otherwise
  the assembly reads themselves. For a full reads filtering run, select the `_nh_tr_dd` files as the
  assembly reads. **No fill reads** turns Refine assembly off.
- **Template conf:** the conf whose settings (filtering and stage switches, with their comments) are
  copied into every conf; its name and read paths are replaced. It starts as the bundled
  `src/scripts/assembly/assembly.conf`; pick your lab's own conf to use its settings.
- **Output folder:** where the confs are written, as `<name>.conf`. It becomes the batch folder.
  An existing conf there is never overwritten. A sample that already has an output folder there is
  marked: its stages that are switched on will run again.

The preview lists each sample and where its fill reads came from. **Create** is available only when
there are no problems; the confs then become the window's selection, ready to Run, and can still be
edited by hand first. The same is available without the window, for HPC and scripts:

```
src/condaApp/bin/python src/scripts/assembly/make_confs.py --reads clean/*_nh_tr_dd_[12].fastq --out batch/
src/condaApp/bin/python src/scripts/assembly/make_confs.py --reads clean/*.fastq --fill raw/*.fastq \
    --template lab.conf --out batch/
```

It prints the preview, and exits 1 without writing anything if there is any problem (`--no-fill`
turns Refine assembly off).

### Assembly output and intermediate files

Each sample's genome is written to the batch folder (the folder of the first `.conf` selected) as
`<Project_name>_genome.fasta`. Each sample also gets its own folder, `<Project_name>/`, holding
`logFile.log`, `tools.log`, a copy of its conf and one folder per stage.

The window's **Leave intermediate files** setting is `No` by default. With `No`, when a sample
completes, GRACy removes its **intermediate files**: the files the stages write for their own work. It
keeps:

- the sample's logs and conf;
- each stage's result, which a later run with that stage switched off reads (e.g. the clean reads in
  `1_cleanReads/`, `2_spadesAssembly/scaffolds.fasta`, each stage's genome or scaffold);
- `2_spadesAssembly/assemblyStatistics.txt`, `3_scaffoldsOrientation/insert_size_histogram.pdf` and
  `5_refineAssembly/notRefined.txt` (the gaps left open);
- in `6_createConsensus/`: `dedupped.bam` (+ `dedupped.bai`) and `output_filtered.vcf.gz`
  (+ `.tbi`). These are the reads and the variants against `6_createConsensus/<Project_name>_genome.fasta`,
  the genome *before* the last consensus was applied, not against the delivered genome.

`logFile.log` ends with a line saying how many files were removed and how much space they took. A
sample that fails keeps everything, for diagnosis. If a file can't be removed (for example, no
permission), the sample still completes, with a warning in its log and in the batch summary. Choose `Yes` to keep every file. On the bundled
test data, `No` leaves about 140 MB in a sample folder; `Yes` leaves about 1 GB.

A script to auto-generate config files for batch runs is available at: https://github.com/Kosennai/GRACy-Auto-Config-Maker

---

## Reference Data

The `data/merlinReference/` directory contains the HCMV Merlin strain reference genome (NC_006273.2) and pre-built Bowtie2 and BLAST indices used for scaffolding. This is the default reference for HCMV workflows.

---

## Test Dataset

A small test dataset (synthetic HCMV reads) is in `testDataset/reads/`. Use with `data/assembly.conf` as a quick end-to-end check after installation.

---

## Known Issues

- Paths with spaces in project names or file paths will cause pipeline failures (shell quoting issue)
- GRACy no longer uses Python 2. If you installed before this change, the old `src/conda2/` folder is unused and can be deleted.
- The bundled environments still run on end-of-life Python 3 versions (3.6/3.7) with older tool versions; moving to current ones is tracked in #61
- No Windows or macOS support

---

## License

GPL-3.0 — see `license.txt`.
