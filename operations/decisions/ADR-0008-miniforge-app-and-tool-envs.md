# ADR-0008 — Miniforge, an app env separate from the tool envs, each env locked

- **Status:** accepted
- **Date:** 2026-12-08
- **Supersedes:** [ADR-0001](ADR-0001-pin-miniconda3-py37.md) (pin Miniconda3 to a Python 3.7 build)

## Context

Before this, GRACy ran on Miniconda 23.1 with a Python 3.7 base env (ADR-0001) that held both GRACy's
own Python (PyQt5 5.9.2, Biopython 1.76, matplotlib, numpy) and about 25 pinned bioinformatics tools.
The tools' old builds only solve with Python ≤ 3.7, which is why the whole env was pinned to an
end-of-life Python.

`install.sh` also installed from Anaconda's `defaults`/`anaconda` channels. Their terms need a paid
licence for organisations of 200+ people, which Anaconda has enforced with universities since 2024.
And its `conda config --add channels bioconda` wrote `~/.condarc` in the user's home, listing
`defaults`, so every later conda on the machine picked Anaconda's channels up too.

#61 (grilled 2026-12-07) decided to split the two, then move the tools one step at a time (#194–#200).
This is step 1 (#193): nothing a tool does may change.

## Decision

1. **Miniforge, pinned to a release** (`MINIFORGE_VERSION` in `install.sh`, 26.9.4-2), installed in
   `src/miniforge`. Only **conda-forge** and **bioconda**. The one exception is bam2fastq 1.1.0, which
   exists only on its author's channel (`yuxiang`) until #200 replaces it.
2. **Separate envs, each a folder under `src/`**, the layout `condaSpades` and `condaLegacy` already had:

   | Env file | Folder | What |
   |---|---|---|
   | `envs/app.yml` | `src/condaApp` | GRACy's own Python: **3.12**, PyQt5 5.15, Biopython 1.86 (1.88 since #225), matplotlib, numpy, Pillow. `GRACy.py`, every module and every helper script (`python3`) run on it. |
   | `envs/tools.yml` | `src/condaTools` | Every tool at **its Miniconda-era version**, on the Python 3.7 they need. |
   | `envs/spades.yml` | `src/condaSpades` | SPAdes 4.2.0 (ADR-0002), unchanged. |
   | `envs/legacy.yml` | `src/condaLegacy` | ragout, mummer, bcftools, lofreq (ADR-0005), unchanged. |

   The runner's table (`toolrunner.TOOLS`) maps each tool to its env. `bowtie2-build`, a Python
   wrapper, is run by the tools env's Python. PATH (`toolpath`) gets `condaTools`, then `condaLegacy`.
3. **Each env has a file and an explicit lock.** `envs/<env>.yml` holds exact versions for what GRACy
   and its tools use directly. `envs/<env>.lock` (`conda list --explicit --md5`) holds every build, and
   is what `install.sh` installs, so nothing is solved at install time. `envs/lock.sh` regenerates a
   lock from its file. The spades and legacy locks were first written from the installed envs, so
   fresh installs match the envs already in use.
4. **`install.sh` is one `conda create --file envs/<env>.lock` per missing env.** It runs conda with a
   scratch `HOME`, so no user config can add a channel, and it never writes conda config. Re-running it
   installs any missing env and leaves the others alone. **The old `src/conda` is left in place** with a
   note that it can be deleted, as #17 did with `src/conda2`.
5. **The path to the end state** (from grilling #194–#200). Each tool moves into a **`current` env**
   (`envs/current.yml`, **Python 3.11**: the newest that every tool in it has a build for, since
   khmer 3.0.0a3's builds stop at 3.11) once it passes its step's bar, and `tools` shrinks to empty and
   is removed (#200). PATH order is `current`, `tools`, `condaLegacy` (#195). An upgraded tool that
   can't share `current`'s libraries gets its own env until it can (#198: lofreq 2.1.5 pins htslib
   < 1.25). `condaLegacy` stays for good, for tools frozen at their last release (ragout 2.3 needs
   Python ≤ 3.8, and mummer 3.23 goes with it). End state: `app` + `current` + `condaSpades` + `condaLegacy`.

## Why

- **Split, not one env:** GRACy's Python can only leave 3.7 if the tools stop sharing its env. The runner
  already mapped tools to envs, so the split is a table change, not a rewrite.
- **Sibling folders, not `src/miniforge/envs/…`:** they keep the runner's "one folder under `src/` per
  env" and match `condaSpades`/`condaLegacy`. **Reusing `src/conda`** would have meant deleting a
  working 8 GB env on re-install, with nothing to fall back on.
- **Locks, not files alone:** a file with exact versions still solves at install time, and the builds it
  picks drift as channels change. The lock pins every build.
- **Biopython 1.86, not the newest (1.88):** 1.86 is the newest that still has `Bio.pairwise2`
  (annotation, the two joiners) and still skips text before a FASTA's first record. 1.87 raises on it,
  and the failing-sample smoke test's `broken.fasta` must reach makeblastdb. (Lifted by #225: see
  its addendum.)
- **What had to change with the channels** (none of it in a tool): Python 3.7.13 → 3.7.12 and
  openjdk 8.0.152 → 8.0.514 (Anaconda builds; conda-forge's nearest), curl 7.69.1 → 7.68.0 (7.69.1
  conflicts with r-base 3.6.1, which picard's histogram needs), and about 50 system libraries. The
  libraries the tools read and write with are held: htslib 1.10.2, dnaio 0.3 and xopen 0.7.3
  (cutadapt's), screed 1.0.4 (khmer's), fastqc 0.11.8, r-base 3.6.1, perl 5.26.2.

## Consequences

- **The bar for this step:** every golden byte-identical except the genotype plot PNG (a new
  matplotlib), approved side by side. Any other difference is a bug.
- **Python 3.12 / numpy 2 changes in GRACy's code:** `getBestAssembly.py`'s N50 index
  (`int(ind[0][0])`), and the genotyping import guard checks only Qt and matplotlib, since Biopython's
  SeqIO imports numpy itself.
- **`Bio.pairwise2` is deprecated.** A later Biopython will remove it, so the joiners and annotation
  will need `Bio.Align.PairwiseAligner`, with their own bar. (Done in #225.)
- **Existing installs:** re-running `install.sh` adds Miniforge, `condaApp` and `condaTools` (several
  GB), and rewrites `GRACy.py`'s shebang. The old `src/conda` can then be deleted by hand.
- **A user's `~/.condarc` written by the old installer is left as it is.** GRACy no longer reads it,
  but other condas on the machine still do. Since #226, `install.sh` points out any user-level conda
  config listing `defaults` under `channels` (`src/scripts/utils/check_condarc.sh`): it names the file
  and line, and how to remove it, and never edits it.

## Addendum: the current env's first tool, samtools 1.25 (#194, 2026-12-09)

- **`envs/current.yml` (Python 3.11) is created, as `src/condaCurrent`,** with `samtools=1.25` pinned
  exactly (it brings the shared htslib 1.25). samtools leaves the tools env, whose lock loses only
  samtools 1.3.1; tabix/bgzip 1.11 and htslib 1.10.2 stay there until #196. PATH order is
  `condaCurrent`, `condaTools`, `condaLegacy`. On an existing install, `condaTools` keeps its unused
  samtools 1.3.1 until that env goes (#200).
- **`mpileup` keeps 1.3.1's depth cap:** samtools 1.9 raised the default from 250 to 8000, so the 3
  assembly sites pass `-d 250` (guarded by `tests/test_mpileup_depth_cap.py`). Raising it is a change
  of method, not of tool: #208.
- **The bar (#61):** every smoke mode of every module byte-identical except the SNP-calling BAMs, whose
  headers gain samtools 1.25's two `@PG` lines (view, sort); their `@HD`/`@SQ` lines and every alignment
  record are unchanged, and the VCFs and tables are byte-identical. Those goldens were re-recorded
  (approved).

## Addendum: bwa 0.7.19 and bowtie2 2.5.5 to the current env (#195, 2026-12-09)

- **Two steps, each through the bar:** first bwa (0.7.17 → 0.7.19), then bowtie2 (2.3.5.1 → 2.5.5).
  The tools env loses bwa, bowtie2 and bowtie2's tbb; the current env gains only those, plus the pin
  below. `bowtie2-build`, a Python wrapper, runs on the current env's Python, and `bowtie2_index`
  puts `-q` before the files (the wrapper sizes the index from its second-to-last argument).
- **perl is held at 5.26.2 in the current env.** bwa pulled in perl 5.44, and the current env's bin is
  first on PATH, so every `#!/usr/bin/env perl` tool (trim_galore, prinseq, fastqc, the bowtie2
  wrapper, GapFiller) would have changed interpreter. It holds the tools env's perl until #200.
- **GapFiller is given its bwa (`-B`)** instead of building a path from the installation folder (`-q`);
  the 3 call sites pass the runner's bwa. `tests/test_no_fixed_tool_paths.py` keeps any script under
  `src/scripts` from naming a current-env tool by a fixed env path.
- **Locks change one package at a time:** a fresh solve moved unrelated builds, so `envs/lock.sh`
  gained `--add <env> spec…` and `--remove <env> name…`, which start from the env's current lock.
- **Existing installs follow the locks:** each env keeps a copy of the lock it was made from
  (`.gracy-env.lock`). When `envs/` has a different lock, `install.sh` brings the env to it
  (`conda install --file`: adds and replaces, never removes, so the tools env keeps its old bwa and
  bowtie2, unused, until #200) and writes the copy only if that succeeds.
- **The bar (#61):** bwa: all 6 assembly modes byte-identical. bowtie2: every smoke mode of every
  module byte-identical except the SNP-calling BAMs, whose bowtie2 `@PG` line names 2.5.5; every
  alignment record (MAPQ included) is unchanged, and the VCFs and tables are byte-identical. Those
  goldens were re-recorded (approved). The shipped prebuilt `.bt2` indexes were built by an older
  bowtie2 and are read unchanged by 2.5.5; they were not rebuilt.

## Addendum: picard, java, varscan, tabix and bgzip to the current env (#196, 2026-12-09)

- **Four commits, the bar after each:**
  1. Assembly reads picard's mean insert size by column name (the row after `MEDIAN_INSERT_SIZE`), not
     line 8 column 6, so a change to the comment lines above the table can't move it. picard 2.21.9
     and 3.5.0 give the same number on the same BAM; both outputs are test fixtures.
  2. tabix and bgzip are htslib 1.25's (already in the current env since #194); tabix 1.11 and its
     htslib 1.10.2 leave the tools env.
  3. picard 3.5.0 (needs Java 17+) with **openjdk 21.0.10** and **r-base 4.6.2** (the insert-size
     histogram); `java` moves too, so picard, varscan's wrapper and webin-cli 4.2.0 share one Java.
     picard 2.21.9, openjdk 8 and r-base 3.6.1 leave the tools env.
  4. varscan 2.4.4 → 2.4.6 (changes only to `mpileup2somatic`, unused).
- **A fresh solve for step 3:** `lock.sh --add` freezes the env's packages, and r-base needs older or
  rebuilt shared libraries than the env had. The whole current env was re-solved instead; among its
  existing packages only icu (79.1 → 78.3), libpsl and libsqlite moved; every tool's build stayed.
  `--add` remains the default; a fresh solve is for a step whose new package can't be added on top.
- **webin-cli runs on Java 21:** the ENA smoke test stubs `java`, so `verify_toolchain.sh` runs the
  real jar (`-version`) on the current env's Java.
- **The bar (#61):** assembly byte-identical after every step (6 modes); after step 3, ENA submission
  byte-identical and SNP calling identical except the deduplicated BAMs' MarkDuplicates `@PG` line
  (every record and duplicate flag unchanged; that golden re-recorded, approved); after step 4,
  assembly byte-identical (varscan's only user). picard 3.5 with R 4.6 draws the same histogram.

## Addendum: bcftools 1.25 to the current env (#197, 2026-12-09)

- **Three commits, the bar after each:**
  1. Both `bcftools consensus` calls in assembly name their reference with `-f` instead of reading it
     on stdin (which bcftools' manual never documents). An overlap probe (`test_bcftools_consensus`:
     a SNP inside a deletion, two SNPs at one site, deletions inside deletions, …) gives the same
     sequences, skipped sites and applied count on 1.11 and 1.25.
  2. bcftools 1.25 moves to the current env, on the same htslib 1.25 as samtools, and leaves the
     legacy env.
  3. Both calls pass **`-s -`** (ignore samples, apply every REF→ALT). Given no sample, 1.11 applied
     every ALT; 1.25 reads the first sample's FORMAT/GT and writes an IUPAC code for each
     heterozygous call. varscan's VCF has a sample column, so assembly `--variant-reads` got IUPAC
     bases and lastz stopped in stage 6 (step 2's bar). With `-s -`, 1.25's output on that run's VCF
     is byte-identical to 1.11's; a heterozygous-call probe pins it.
- **r-base and openjdk re-pinned (decided):** bcftools 1.25's only htslib-1.25 build needs gsl 2.6;
  r-base 4.6.2 needs gsl 2.7+ and openjdk 21.0.10 needs icu ≥78. The only solve is **r-base 4.2.3**
  and **openjdk 21.0.8** (icu 75.1). picard needs only Java 17+ and draws its histogram on either R.
  The current env was re-solved fresh; samtools, htslib and every tool build stayed. python moved
  3.11.18 → 3.11.14 (the env's own Python; GRACy runs on `condaApp`'s).
- **An updated env keeps what its lock dropped:** re-running `install.sh` on the old env left
  libpython 3.11.18 beside python 3.11.14, both owning `libpython3.11.so`. The env was recreated
  from its lock; the fix to `install.sh` is #231.
- **The bar (#61):** every smoke mode of every module matches its golden (no golden changed);
  webin-cli 4.2.0 runs on openjdk 21.0.8; all 6 assembly modes byte-identical, each consensus call's
  "Applied N variants" equal to bcftools 1.11's.

## Addendum: lofreq 2.1.5 in its own env; condaLegacy kept for good (#198, 2026-12-09)

- **Its own env, `condaLofreq`:** every bioconda build of lofreq 2.1.5 (17 builds, the newest build 16)
  pins `htslib <1.25`, so it can't share `current`'s htslib 1.25. The rule (decided grilling #198):
  **an upgraded tool that can't share `current`'s libraries gets its own env until it can.**
  `envs/lofreq.yml` pins `lofreq=2.1.5` and `htslib=1.24` (Python 3.11); `toolrunner.TOOLS` maps
  `lofreq` there. It moves into `current` once a build against `current`'s htslib exists; `current`'s
  pins stay (no htslib downgrade).
- **Not on GRACy's PATH:** call-parallel's Python wrapper starts `lofreq`, `bcftools` and (by its
  shebang) `python` by bare name. The `lofreq` binary puts its own bin first on PATH before it starts
  the wrapper, so all three are this env's even with `condaLegacy`'s old 2.1.3.1 still installed
  (#231); the merged VCF names bcftools 1.24, this env's.
- **ADR-0005's patch kept:** 2.1.5's wrapper has the same `/` at its region-splitting stop. Patched
  (`patch_lofreq.sh`, was `patch_condalegacy.sh`), it splits the genome as patched 2.1.3.1 did
  (merlinVar, 4 threads: first region 1–14727; unpatched 2.1.5: 1–29455).
- **`condaLegacy` stays, for good** (decided): ragout 2.3 (2019, needs Python <3.9) and mummer 3.23,
  frozen at their last release. The fold into `tools` is dropped; #61's end state is `app` +
  `current` + `condaSpades` + `condaLegacy` (+ `condaLofreq` while it needs its own htslib).
- **The bar (#61, plus `--pp-threads` 1 and 4):** the same calls as 2.1.3.1 at 1 and 4 threads (3921
  merlinVar records; CHROM/POS/REF/ALT, AF, QUAL and FILTER identical; snpTables byte-identical).
  Bioconda's 2.1.5 wrapper merges regions with `bcftools concat` instead of `lofreq vcfset`, so the
  VCFs differ only by AF's trailing zeros and header lines; both SNP-calling VCF goldens re-recorded
  (approved).

## Addendum: the annotation tools to the current env; bedtools held (#199, 2026-12-10)

- **Moved unchanged, at their last releases:** exonerate 2.4.0, cd-hit 4.8.1, cap3 10.2011. **blat
  removed:** installed but never called.
- **Upgraded:** lastz 1.04.00 → 1.04.60 (bioconda's "1.0.4" is lastz 1.04.00, 2017-03-12) and
  blast 2.9.0 → 2.17.0 (blastn, tblastn, makeblastdb).
- **bedtools held at 2.29.2, in `tools`** (decision 5: a tool that fails is held). From 2.30.0,
  `bamtofastq` writes every record twice (bedtools2 issues #956, #1058, #1132; fixed on master after
  2.31.1, the latest release). `joinScaffolds.py` feeds its output to cd-hit-est. The bar never
  reached it (the joiner is the fallback); measured on the joiner's own input, 2.31.1 wrote the same
  489 reads twice each. 2.29.2 can't join `current` (it needs xz 5.2; `current` has 5.8), so
  `tools` doesn't empty here. `tests/test_bedtools_bamtofastq.py` fails on a bedtools that repeats
  records; move bedtools once a release carries the fix. `install.sh` marks `tools` by bedtools now.
- **BLAST+'s release notes were unreadable** (NCBI's Bookshelf page answers with a CAPTCHA), so
  2.9.0's and 2.17.0's `-help` were diffed: `makeblastdb` builds v5 databases by default (was v4;
  GRACy builds each database fresh) and splits at 3GB (was 1GB); `-task`, `-evalue`, `-dust`, outfmt
  6's columns and `-num_threads` keep their defaults; `-out` names must be under 256 characters
  (GRACy's are ≤ 28).
- **Measured directly, beyond the bar:** lastz's three GRACy calls on 7 HCMV genomes,
  byte-identical. blastn's calls (default megablast and `-task blastn`), byte-identical. tblastn
  (40 loci × 7 genomes): the same hits, but 43 of 280 outputs differ in bit score (+1 to +26),
  e-value and some HSP ends.
- **The bar, after each step:** every golden matched (genotyping, SNP calling, reads filtering, ENA
  submission and annotation in all three modes; 6 assembly modes with the consensus calls' applied
  counts unchanged). Annotation picks the same models with 2.17.0's tblastn.

## Addendum: the reads tools, perl and curl to the current env; bam2fastq replaced (#200, 2026-12-10)

- **perl 5.32.1 and curl 8.23.0 moved** (no step had covered them). perl-perl4-corelibs has no 5.32
  build, so GapFiller's one use of it (`require "getopts.pl"`) is core `Getopt::Std` now; GapFiller,
  `vcf-sort` and prinseq write byte-identical output on 5.32. curl is 8.23.0, not 8.24.0: 8.24.0 needs
  a newer libcurl, which htslib and blast link.
- **Moved unchanged, at their last releases:** khmer 3.0.0a3 (with screed 1.0.4 and libgomp), prinseq
  0.20.4, fastuniq 1.1, fastx_toolkit 0.0.14.
- **bam2fastq replaced** (decision 1's one exception to the channel rule, gone): `bamfastq.bam_to_fastq`
  runs `samtools collate -f` then `samtools fastq -N` with each site's filter (all reads; aligned:
  `-F 0x904`; unaligned: `-F 0x900 -f 4`), writing only complete pairs as bam2fastq did. Byte-identical
  to bam2fastq on real BAMs with each filter; it leaves out secondary and supplementary records, which
  bam2fastq paired with their primary (bowtie2, as GRACy runs it, writes neither).
- **Upgraded:** trim-galore 0.5.0 → 0.6.11 (the Perl wrapper's last; the Rust 2.x line is #215) with
  cutadapt 2.6 → 5.2 (dnaio 1.2.5, xopen 2.1.0; fastqc 0.13.0 comes with it, never run: GRACy doesn't
  pass `--fastqc`). trim_galore is given the runner's cutadapt (`runner.argv`), not a fixed path, and
  reads filtering passes `--paired` (was `-paired`). seqtk 1.3 → 1.5: `sample` draws the same reads
  for a seed (`tests/test_seqtk_sample.py`). jellyfish 2.2.10 → 2.3.1 (packaged as `kmer-jellyfish`);
  #149's `-s 100M` stays.
- **Measured directly, beyond the bar** (`tests/_results/bar200/`): trim_galore's two GRACy calls on
  the sample reads, byte-identical (the reads carry no adapter, so both versions fall back to the
  Illumina adapter: this shows quality trimming and pairing, not adapter matching on real libraries);
  getBestAssembly's 30 subsamples, byte-identical; every k-mer count at k=17 and k=50, identical.
- **`tools` is not removed.** It holds only bedtools 2.29.2 (and Python 3.7), held since #199: no
  release's `bamtofastq` writes each read once, and 2.29.2 can't share `current`'s xz. Kept as it is
  (maintainer, 2026-12-10). The end state is `app` + `current` + `condaSpades` + `condaLegacy` +
  `condaLofreq` + `tools` (bedtools) until a bedtools release carries the fix.
- **`tools` stays on Python 3.7** (end of life June 2023), the one env on an unsupported Python
  without a tool that needs it (`condaLegacy`'s 3.6 is ragout's limit, ADR-0005). bedtools is C++ and
  never runs it: it is the old env's, kept so the lock changes only by the tools removed from it
  (#195's `--remove`). Re-solving `tools` on a supported Python would be a change to bedtools' only
  env for no gain, with its own bar; it goes when `tools` does (maintainer, 2026-12-10, closing #61).
- **The bar, after each of the six steps:** every golden matched (genotyping, SNP calling, reads
  filtering, ENA submission and annotation in all three modes; 6 assembly modes with the consensus
  calls' applied counts unchanged). No golden re-recorded.

## Addendum: an env that differs from its lock is rebuilt from it (#231, 2026-12-11)

Supersedes #195's "Existing installs follow the locks" and #197's "An updated env keeps what its lock
dropped".

- **An env is up to date when its packages are exactly its lock's:** `install.sh` compares
  `conda list -p <env> --explicit --md5` with the lock's package lines, both sorted. `.gracy-env.lock`
  is no longer written; an old one left in an env is ignored. The comparison also catches what the
  copy couldn't see: an env "updated" by `conda install --file` already had a copy equal to its lock.
- **One that differs is rebuilt, not updated in place:** `conda install --file` adds and replaces but
  never removes, and `conda remove --force` of the extras would take files a kept package shares (libpython
  and python). A conda env can't be moved (its path is written into its files), so the old env is
  moved aside (`<env>.old`), the env is created at its real path, and the old one is deleted once the new
  one has its check binary and matches its lock; otherwise the old one is put back. A run stopped
  mid-rebuild leaves `<env>.old`, which the next run restores first unless the new env was complete. A
  package added to a GRACy env by hand is removed by the rebuild. Peak disk: the old env plus the new one.
- **On the dev box** the first run rebuilt `condaTools` (30 packages its lock doesn't list: every moved
  tool's old copy; 1.8 GB → 1.4 GB) and `condaLegacy` (bcftools 1.11 and lofreq 2.1.3.1, moved out in
  #197 and #198); the other four already matched. A second run found all six up to date.
- `verify_install.sh` already compares each env with its lock (#193, `condaLofreq` added in #61).

## Addendum: Biopython 1.88; the 1.86 hold lifted (#225, 2026-12-11)

- **`Bio.pairwise2` is gone from GRACy:** the joiners imported it and never called it (the imports are
  deleted). Annotation's three `localxx(a, b, score_only=True)` calls are one helper,
  `_local_identity_score`, on a module-level `PairwiseAligner` (local; match 1, mismatch 0, gaps 0).
  Its test compares it with scores recorded from `pairwise2` on 1.86: fixed cases, 300 seeded random
  protein pairs and all 2704 ordered pairs of UL4's 52 models. An empty sequence scores 0.0
  (`pairwise2` returned `[]`); annotation never passes one.
- **Annotation checks each genome itself** (`check_genome`, first in stage "gene models"): the first
  non-blank line starts with `>`, there is one record, and it has sequence. Otherwise the genome fails
  with `GenomeFileError` saying why, and the batch carries on. A leading comment is refused, not
  skipped, so 1.87's refusal of one never reaches a user. A multi-record file was silently
  mis-annotated before (the last record, with BLAST hits from all of them). The failing-sample smoke
  test's `broken.fasta` now fails with GRACy's message, not makeblastdb's. Only the genome given to
  annotate is checked; other FASTA inputs are GRACy's own or a tool's output.
- **The bump:** `biopython=1.88` in `envs/app.yml`; `envs/lock.sh --add app biopython=1.88` changed
  only that package in `app.lock`. One test changed with it: the lncRNA helper's makeblastdb-failure
  test used `broken.fasta`, which 1.88's parser now refuses first; it uses an empty genome instead.
- **The bar, after each of the three commits:** every golden byte-identical (all 22 runs: every
  assembly mode, annotation plain, failing-sample and window, and the other modules), each assembly
  mode's applied counts equal to the baseline's, and no `BiopythonDeprecationWarning` in any log after
  the input check (step 1's two came from Biopython skipping `broken.fasta`'s first line). No Biopython
  change between 1.86 and 1.88 showed in an output, so none needed explaining.

## Addendum: assembly's mpileup cap raised to 8000 (#208, 2026-12-11)

The #194 addendum kept samtools 1.3.1's `mpileup` cap of 250 reads per position (`-d 250`). #208 raised
it to `-d 8000`, samtools' own default since 1.9, still written explicitly at all three assembly sites
and guarded by `tests/test_mpileup_depth_cap.py`. A consensus stage now logs where coverage reaches the
cap (`src/scripts/utils/pileupcap.py`). It's a change of method, not of tool: testDataset never passes
250, so every golden is byte-identical, and the deep-sample comparison and the maintainer's verdict are
in #208's PR.
