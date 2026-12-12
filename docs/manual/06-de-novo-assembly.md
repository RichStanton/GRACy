# 6. De novo assembly

*Still to be written ([#270](https://github.com/RichStanton/GRACy/issues/270)).* This chapter will cover what assembly does, its six stages, a walkthrough on the test dataset, the conf reference and creating a batch's confs with `make_confs.py`, and its outputs, gaps, missing ends and warnings and how to read them.

Until then, this is what the README said about it.

## Assembly config file

Assembly reads one `.conf` file per sample. Use `data/assembly.conf` as a template. Each line is a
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

## Creating the confs from read files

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

## Assembly output and intermediate files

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
