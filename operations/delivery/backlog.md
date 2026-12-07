# Backlog

Git-tracked mirror of the work items (open and closed). The **source of truth is GitHub Issues** on
`RichStanton/GRACy` — this file is a convenience index so the backlog is visible in the repo.
Filed 2026-07-09 from `../architecture/improvement-plan.md` + `../../agent_workspace/planning/code_review.md`.

Issues: <https://github.com/RichStanton/GRACy/issues>

## Confirmed bug hotfixes — `ready-for-agent`

| # | Title | Blocked by | State |
|---|---|---|---|
| [#2](https://github.com/RichStanton/GRACy/issues/2) | BUG-1: `toPlainText` missing `()` — guard never fires (6 modules) | — | ✅ closed (PR #18) |
| [#3](https://github.com/RichStanton/GRACy/issues/3) | BUG-2: `completeGenome.py` writes `firstPortion` as last portion → silent wrong genome | — | ✅ closed (PR #25) |
| [#4](https://github.com/RichStanton/GRACy/issues/4) | BUG-3: `genotypingQt.py` hardcodes `16` instead of `kmerLength` | — | ✅ closed (PR #19) |
| [#5](https://github.com/RichStanton/GRACy/issues/5) | BUG-4: `warnings` used before declaration in `annotationQt.py` | — | ✅ closed (PR #21) |
| [#6](https://github.com/RichStanton/GRACy/issues/6) | BUG-5: hardcoded HCMV genome size `235646.0` in `readsFilteringQt.py` (×2) | — | ✅ closed (PR #20) |

## Bugs from testing — `ready-for-agent`

| # | Title | Blocked by | State |
|---|---|---|---|
| [#23](https://github.com/RichStanton/GRACy/issues/23) | BUG-6: `QMessageBox` never imported in assembly/annotation/snpCalling — input guards raise NameError to terminal (latent bug unmasked by #2) | — | ✅ closed (PR #24) |
| [#30](https://github.com/RichStanton/GRACy/issues/30) | BUG-7: SPAdes 3.12 segfaults on WSL2 (spades-core/-hammer) — assembly can't run (`ready-for-human`) | — | ✅ closed (PR #35) |
| [#33](https://github.com/RichStanton/GRACy/issues/33) | BUG-8: `varscan` silently no-ops without system `java` on PATH — SNP calling/consensus (`ready-for-human`) | — | ✅ closed (PR #36) |
| [#37](https://github.com/RichStanton/GRACy/issues/37) | BUG-9: `mergeQualFilteredMates.py` writes reads in random set order → assembly not reproducible | — | ✅ closed (PR #38) |
| [#52](https://github.com/RichStanton/GRACy/issues/52) | BUG-10: prinseq exits 0 on bad input; truncated FASTQ silently loses reads (fixed: runner treats prinseq's `ERROR:` stderr line as a failure, ADR-0004 addendum; line-break cuts → #86) | — | ✅ closed (PR #87) |
| [#54](https://github.com/RichStanton/GRACy/issues/54) | Harden: `tabix -f` so a stale index can't make consensus skip variants (edge case; no observed impact) | — | ✅ closed (PR #55) |
| [#108](https://github.com/RichStanton/GRACy/issues/108) | GUI doesn't scale on high-DPI displays: tiny at 100%, text cut off when Linux scaling is raised (fixed: `uiscale.py`, one factor from `GRACY_SCALE`, else the user's `QT_SCALE_FACTOR`, else `Xft.dpi` ÷ 96 floored at 1; each module sets `QT_SCALE_FACTOR` + `QT_FONT_DPI=96` before its QApplication; launcher layout scales; 7 labels cut off at 1× widened. Laptop/VM check by maintainer pending; assembly and genotyping smoke not run) | — | ✅ closed (PR #114) |

## Improvement plan — mechanical (`ready-for-agent`)

| # | Title | Blocked by | State |
|---|---|---|---|
| [#7](https://github.com/RichStanton/GRACy/issues/7) | Delete the dead non-Qt twins (+ `.bak`, `._*` copies) | — | ✅ closed (PR #27) |
| [#8](https://github.com/RichStanton/GRACy/issues/8) | Repo hygiene — un-track Miniconda installers/junk; extend `.gitignore` | — | ✅ closed (PR #27) |
| [#9](https://github.com/RichStanton/GRACy/issues/9) | Fix committed `GRACy.py` artifact + hardcoded HPC path | — | ✅ closed (PR #26) |
| [#10](https://github.com/RichStanton/GRACy/issues/10) | Polish — `>null`→`/dev/null` (201×), typos, fork README | — | ✅ closed (PR #28) |
| [#11](https://github.com/RichStanton/GRACy/issues/11) | End-to-end smoke test on `testDataset/` + CI (safety net) | — | ✅ closed (PRs #32, #39, #40, #41) |

## Improvement plan — structural (`ready-for-human`, HITL)

| # | Title | Blocked by | State |
|---|---|---|---|
| [#12](https://github.com/RichStanton/GRACy/issues/12) | Command-runner module `run(tool, *args)` — path + return-code check + logging (design in [ADR-0004](../decisions/ADR-0004-command-runner.md)) | — | ✅ closed (PR #51) |
| [#13](https://github.com/RichStanton/GRACy/issues/13) | Alignment helper, **rescoped 2026-12-05** to the five plain bowtie2 → view → sort sites, behaviour identical (`utils/alignment.py`; goldens unchanged) — `ready-for-agent` | #12 | ✅ closed (PR #97) |
| [#14](https://github.com/RichStanton/GRACy/issues/14) | Extract a headless pipeline module (GUI↔pipeline seam); **grilled 2026-12-06** (decisions on the issue, [ADR-0007](../decisions/ADR-0007-headless-assembly-pipeline.md)): assembly only; `utils/assemblypipeline.py` with `assemble_batch` + `assemble_sample`, `RunSettings` (+ `AssemblyConfig.source_path`), `log`/`on_sample` callbacks, `SampleResult.genome`; one private function per stage, moved without tidying; pipeline owns and restores the working directory; GUI stays blocking; new tests run in CI without Qt; all four goldens byte-identical; **Batch folder** and **Run settings** to the glossary — `ready-for-agent` | — | ✅ closed (PR #131) |
| [#15](https://github.com/RichStanton/GRACy/issues/15) | Config module — keyed, validated `.conf` parsing; **rescoped 2026-12-05** in a grill session: unblocked from #14 (a first slice of it), assembly-only `utils/assemblyconf.py`, same file format read by key, every conf in a batch checked before any sample runs; decisions on the issue (done: `utils/assemblyconf.py`, `load_all` before the sample loop, one dialog listing every problem and nothing runs; red on master: a moved line named the folder `no/`, swapped `minQualMean`/`minLen` filtered out every read, `YES` skipped stage 1, relative paths not found; all four goldens unchanged) — `ready-for-agent` | — | ✅ closed (PR #109) |
| [#106](https://github.com/RichStanton/GRACy/issues/106) | Remove `qualityFiltering.conf`: stage 1 calls `qualityfilter.quality_filter()` with the config (option chosen: function call) (follow-up from the #15 grill; fits #14) — `ready-for-human` | — | ✅ closed (PR #121) |
| [#16](https://github.com/RichStanton/GRACy/issues/16) | `os.system` → no shell; **rescoped 2026-12-05** to the launcher's six module starts (install paths with spaces broke every button; fixed: `launcher.py`, Popen argument list, reaping, error dialog) — `ready-for-agent` | #12 | ✅ closed (PR #95) |
| [#17](https://github.com/RichStanton/GRACy/issues/17) | Replace the Python 2 env with `condaLegacy` (Py 3.6); **now `ready-for-agent`**, design in [ADR-0005](../decisions/ADR-0005-replace-python2-env-with-condalegacy.md) | — | ✅ closed (PRs #62, #64) |
| [#61](https://github.com/RichStanton/GRACy/issues/61) | Move all envs to a supported Python and current tool versions (step 2) — `ready-for-human` | #17 | open |
| [#63](https://github.com/RichStanton/GRACy/issues/63) | SNP calling: lofreq call-parallel's quality threshold depends on thread count (undercounts tests) — not reproducible: the "69" was lofreq's default `-q`/`-Q`; with the module's `-q 30 -Q 30`, `call` 59 and `call-parallel` 60 at any thread count (rounding) — `ready-for-human` | — | ✅ closed, not reproducible |
| [#65](https://github.com/RichStanton/GRACy/issues/65) | `verify_toolchain.sh` still checks SPAdes in the base env (false `MISSING-BIN`) (fixed: SPAdes checked in condaSpades; a missing interpreter-run script is now MISSING-BIN, not a false ok) — `ready-for-agent` | — | ✅ closed (PR #88) |
| [#73](https://github.com/RichStanton/GRACy/issues/73) | BUG-12: SNP calling's per-sample SNP table never reaches the output folder (`mv … ./`+absolute path) (fixed with #82: delivered as `<sample>_snpTable.txt`; table header + order fixed) — `ready-for-agent` | #68 | ✅ closed (PR #85) |
| [#75](https://github.com/RichStanton/GRACy/issues/75) | BUG-13: reads-filtering summary percentages cut to 4 characters (truncated; small values garbled); "bases covered" is a fraction (fixed: rounded to 2 dp, breadth 0–100; golden re-recorded, only summaryTable.txt changed) — `ready-for-agent` | #69 | ✅ closed (PR #83) |
| [#76](https://github.com/RichStanton/GRACy/issues/76) | BUG-14: reads-filtering "original reads" Merlin statistics are computed after host removal and trimming (fixed, option c: original reads aligned before filtering, filtered-reads rows added, own denominators; golden re-recorded) — `ready-for-agent` | #69 | ✅ closed (PR #84) |
| [#82](https://github.com/RichStanton/GRACy/issues/82) | BUG-15: SNP calling: no alignment BAM in the output with deduplication off; with it on, it's the pre-duplicate-marking BAM, not lofreq's (fixed, option a: lofreq's BAM + .bai as `_alignment_sorted.bam`; Deduplication = No never called SNPs (no index), now does, own golden) — `ready-for-agent` | #68 | ✅ closed (PR #85) |
| [#86](https://github.com/RichStanton/GRACy/issues/86) | Check input FASTQ structure before processing (catches files cut off at a line break, which #52 can't) (done: `fastqcheck.py`, stage "input check" in assembly, genotyping, reads filtering and SNP calling; always on, gzip rejected, trailing blank lines ignored; ADR-0006. Genotyping smoke not verified: jellyfish out of memory on the dev box, same on `master`) | #52 | ✅ closed (PR #107) |
| [#90](https://github.com/RichStanton/GRACy/issues/90) | ENA submission blocks on the terminal: `sys.stdin.read(1)` on every receipt line (fixed in #50's PR) — `ready-for-agent` | — | ✅ closed (PR #93) |
| [#91](https://github.com/RichStanton/GRACy/issues/91) | ENA submission: `accessionNumbersTable.txt` gives every existing sample the last reads-table row's accession (found by #70; fixed: set only from the sample's own row; golden re-recorded, one file) — `ready-for-agent` | — | ✅ closed (PR #94) |
| [#96](https://github.com/RichStanton/GRACy/issues/96) | `install.sh`: refuse installation directories containing whitespace or `` " ' \ $ ` `` (decided in a grill session: refuse, not support; checked first via `check_install_path.sh`) — `ready-for-agent` | — | ✅ closed (PR #98) |
| [#99](https://github.com/RichStanton/GRACy/issues/99) | Stage 5: a gap left open is never reported (`notRefined.txt` is never written, so `logFile.log`'s "not closed" warning can't fire; found by the #58 grill; fixed: both-joiners-failed gaps are written there; the #58 note is now a hard check, golden unchanged) — `ready-for-agent` | #58 | ✅ closed (PR #101) |
| [#102](https://github.com/RichStanton/GRACy/issues/102) | Stage 5: a gap whose joined piece is too short (≤ 1,600 bp) is left open without a report (found fixing #99); grilled 2026-12-06: report only, keep 1,600, line names the joiner, helper `utils/gapreport.py` builds #99's line too — `ready-for-agent` | — | ✅ closed (PR #113) |
| [#103](https://github.com/RichStanton/GRACy/issues/103) | Stage 5: a gap within 3 kb of either genome end is never tried and never reported (found fixing #99; grilled 2026-12-06: stage 5's check is the only place applying the 3 kb rule, now in `gapreport.near_end`; `maskLowCoverage.py`'s filter removed and start/end stretches found; reported as `within 3 kb of a genome end, not tried`; edge tapers under 100 bp skipped; window C dropped, see #116; all three assembly smoke goldens match) | — | ✅ closed (PR #117) |
| [#116](https://github.com/RichStanton/GRACy/issues/116) | Assembly: a region missing near a genome end shortens the genome with no report (found building #103: no reads at Merlin 1,501–2,500 → genome starts at Merlin 2,510, 233,137 bp, nothing in `logFile.log`); **grilled 2026-12-06** (decisions on the issue): report only, as a **missing end** in its own `logFile.log` block; several tolerant Merlin anchors per end, 1,000 bp threshold, "could not check" when no anchor matches; best effort; new `--missing-end` smoke golden — `ready-for-agent` | — | ✅ closed (PR #124) |
| [#122](https://github.com/RichStanton/GRACy/issues/122) | Stage 6: rebuild a missing genome end from the fill reads, not only the assembly reads (option (b) from the #116 grill; changes the genome, needs its own golden) — `needs-triage` | #116 | open |
| [#123](https://github.com/RichStanton/GRACy/issues/123) | Batch summary: show samples that completed with warnings (gaps left open, missing ends) (follow-up from the #116 grill) — grilled 2026-12-06: warnings collected in `ctx.warnings` as they happen; gaps left open, missing ends and ends not checked; "Completed with warnings:" after "Failed:", no change when there are none; ⚠️ icon; **Warning** to the glossary; all five assembly smoke runs — `ready-for-agent` | #116 | ✅ closed (PR #130) |
| [#126](https://github.com/RichStanton/GRACy/issues/126) | Assembly GUI: run the batch on a `QThread` so the window stays responsive (from the #14 grill) — grilled 2026-12-06: worker `QThread` with four signals; inputs disabled during a run, no Cancel; closing refused during a run, Ctrl-C (SIGINT at its default) stops it; `chdir`s kept; batch crashes into a Critical dialog; window tests plus a permanent `--via-window` smoke option; ADR-0007 addendum; assembly only, the other modules' threading is #138–#142 (decision 6 changed 2026-12-06) — `ready-for-agent` | — | ✅ closed (PR #153) |
| [#127](https://github.com/RichStanton/GRACy/issues/127) | Assembly pipeline: remove dead code held back from the #14 move; grilled 2026-12-06: commented-out code (incl. the stage-6 `#if` and two `#break`s), both `sleep(1)`s, the window's 15 unused imports (+ an `ast` guard for both files), whitespace; two commits, the first proved by an `ast.dump()` check; header check moved to #132; build after #129 merges — `ready-for-agent` | #129 | ✅ closed (PR #148) |
| [#128](https://github.com/RichStanton/GRACy/issues/128) | Assembly `logFile.log`: header lines run together (missing newlines); ten "Now exiting" messages that no longer exit (from the #14 grill; grilled 2026-12-06: the nine assembly writes get their `\n`, `SampleLog`'s leading `\n` stays (shared, genotyping golden); "Now exiting" and stage 2's `ERROR!` lines dropped, the raised error already reports it; stage 5's error names the missing file; `Scaffolding finishes at` → `ended at`; CI tests without tools plus a permanent harness check on the timing lines; coverage-gap and plain runs; start after #129 merges) — `ready-for-agent` | #129 (same file) | ✅ closed (PR #154) |
| [#129](https://github.com/RichStanton/GRACy/issues/129) | "Keep intermediate files: No" only cleans up stage 3 (from the #14 grill; grilled 2026-12-06: `No` (still the default) removes everything in the stage folders but a keep-list (hand-offs, logs, the promised BAM/VCF) once a sample completes; failed samples keep everything; `intermediates.py`, called by #14's pipeline; ~686 → ~140 MB on the smoke run; **Intermediate file** to the glossary) — `ready-for-agent` | — | ✅ closed (PR #143) |
| [#132](https://github.com/RichStanton/GRACy/issues/132) | Assembly stage 1 with filtering off can leave later stages in the wrong folder (a re-run with `1_cleanReads/` present ends in the batch folder; Casava-style read names stay in `1_cleanReads/`; found moving the code in #14, kept as it was; not yet reproduced; also pull out stage 1's duplicated read-header check, moved here from #127); grilled 2026-12-06: a re-run with filtering off trusts `1_cleanReads/` and logs it; a first run links (plain) or copies and converts (Casava) into `1_cleanReads/` by path; stage 1 never `chdir`s; one `_fix_casava_names` helper replaces both header checks (from #127); CI tests of the four cases without real tools; plain golden plus a one-off filtering-off Casava run) — `ready-for-agent` | #129 (same file) | ✅ closed (PR #157) |
| [#133](https://github.com/RichStanton/GRACy/issues/133) | Reads filtering: run the pipeline headless, as #14 did for assembly (Qt-free `utils/<module>pipeline.py`, batch + sample functions, run settings, `log`/`on_sample`, `SampleResult`s; moved, not rewritten; golden byte-identical; window stays blocking, threading is #138; to grill: pairing, batch-level inputs, `plotCoveragePlot`) — grilled 2026-12-06: `filter_batch(pairs, …)` / `filter_sample`, pairing stays in the window; `RunSettings` with `batch_dir` and `scratch_dir`; `check_inputs` (today's five checks); plots in `utils/coverageplot.py` with the object API (no Qt/numpy/matplotlib on import); both smoke goldens byte-identical; **Batch folder** widened, **Scratch folder** to the glossary — `ready-for-agent` | — | ✅ closed (PR #159) |
| [#134](https://github.com/RichStanton/GRACy/issues/134) | Genotyping: run the pipeline headless, as #14 did for assembly (Qt-free `utils/<module>pipeline.py`, batch + sample functions, run settings, `log`/`on_sample`, `SampleResult`s; moved, not rewritten; golden byte-identical; window stays blocking, threading is #139; to grill: the Plot action; its golden needs more than 9 GB, so not on the dev box) — grilled 2026-12-06: `genotype_batch(pairs, …)`, sort in the batch, `get_prefix` in a shared `utils/readpairs.py`; typed `RunSettings` without `threads` (unused); the window parses the numbers up front (the one behaviour change); `scratch_dir`; Plot as `utils/genotypeplot.py` with the object API, still its own action; golden on the dev box with nothing else running, else a bigger machine before merge; **Sample** widened, **ID card** added — `ready-for-agent` | — | ✅ closed (PR #164) |
| [#135](https://github.com/RichStanton/GRACy/issues/135) | SNP calling: run the pipeline headless, as #14 did for assembly (Qt-free `utils/<module>pipeline.py`, batch + sample functions, run settings, `log`/`on_sample`, `SampleResult`s; moved, not rewritten; golden byte-identical; window stays blocking, threading is #140; to grill: reference, CDS and annotation files as settings or batch input; both goldens) — grilled 2026-12-06: `call_snps_batch(pairs, …)`, selection order kept, `get_prefix` from `readpairs.py`; the reference, GFF and CDS files in typed `RunSettings` (read from there, not the widgets mid-sample); `check_inputs` with today's five checks; `scratch_dir` (no deletion hazard here); all three smoke modes byte-identical — `ready-for-agent` | — | ✅ closed (PR #166) |
| [#136](https://github.com/RichStanton/GRACy/issues/136) | Annotation: run the pipeline headless, as #14 did for assembly (Qt-free `utils/<module>pipeline.py`, batch + sample functions, run settings, `log`/`on_sample`, `SampleResult`s; moved, not rewritten; golden byte-identical; window stays blocking, threading is #141; to grill: how to split the ~1,260-line `runAnnotation`; window-class helpers; annotation warnings into the summary) — grilled 2026-12-06: `annotate_batch(genomes, …)`; split along the five stages only, the ~990-line locus body moved whole as `_annotate_locus`; `reverse_complement`/`check_cds` unchanged; `RunSettings` = batch folder, installation, `scratch_dir`; annotation warnings stay out of the summary (no follow-up, maintainer's choice); both smoke modes byte-identical; **Batch**/**Genome** widened — `ready-for-agent` | — | ✅ closed (PR #169) |
| [#137](https://github.com/RichStanton/GRACy/issues/137) | ENA submission: run the pipeline headless, as #14 did for assembly (Qt-free `utils/<module>pipeline.py`, batch + sample functions, run settings, `log`/`on_sample`, `SampleResult`s; moved, not rewritten; golden byte-identical; window stays blocking, threading is #142; to grill: credentials out of logs, `repr` and the summary; project/sample creation before the loop; `stopAction`'s mid-run dialogs) — grilled 2026-12-06: `submit_batch(pairs, …)`; `batch_dir` = the start folder (no scratch split; #163); credentials in `RunSettings` with the password `repr=False`; `check_inputs` (six checks); the two pre-loop stops raise `SubmissionStopped`, shown by the window's `stopAction`; accession dicts fresh per run (the one behaviour change); every smoke mode byte-identical, no network, sentinel kept; **Accession**, **Test submission** to the glossary — `ready-for-agent` | — | ✅ closed (PR #172) |
| [#138](https://github.com/RichStanton/GRACy/issues/138) | Reads filtering: run the batch off the GUI thread, as #126 does for assembly (reuses #126's worker, close handling and crash dialog; inputs disabled, no Cancel; `--via-window` smoke option) — grilled 2026-12-06: exactly #126's pattern (`qtbatch.Batch` around `filter_batch`, `setRunning` disables every input and button, today's finish dialog and icon rule, `report_crash`, `guard_close`, SIGINT at its default); plots, mid-run dialogs and the current folder already settled; `qtbatch.py` unchanged; eight offscreen window tests; `--via-window` with `--with-failing-sample`; build after #144 and #161, one at a time — `ready-for-agent` | — | ✅ closed (PR #174) |
| [#139](https://github.com/RichStanton/GRACy/issues/139) | Genotyping: run the batch off the GUI thread, as #126 does for assembly (reuses #126's worker, close handling and crash dialog; inputs disabled, no Cancel; `--via-window` smoke option) — grilled 2026-12-06: exactly #126's pattern, `qtbatch.py` unchanged; `setRunning` disables ten inputs, Plot and the output-folder entry and Change DB included; Plot stays on the GUI thread (under a second, two dialogs); existing window tests wait for the batch, seven new ones; `--via-window` with `--with-failing-sample`, run on the dev box through the scratch `-s 100M` wrapper until #149; one at a time with #151, #152, #168 — `ready-for-agent` | — | ✅ closed (PR #176) |
| [#140](https://github.com/RichStanton/GRACy/issues/140) | SNP calling: run the batch off the GUI thread, as #126 does for assembly (reuses #126's worker, close handling and crash dialog; inputs disabled, no Cancel; `--via-window` smoke option) — grilled 2026-12-06: exactly #126's pattern, `qtbatch.py` unchanged; `setRunning` disables the 13 inputs; `showLine` prints (restored by #170, PR #171), so a crash's traceback reaches the terminal; existing window tests wait for the batch, seven new ones; `--via-window` with `--with-failing-sample`, deduplication on; one at a time with #155, #156 — `ready-for-agent` | — | ✅ closed (PR #177) |
| [#141](https://github.com/RichStanton/GRACy/issues/141) | Annotation: run the batch off the GUI thread, as #126 does for assembly (reuses #126's worker, close handling and crash dialog; inputs disabled, no Cancel; `--via-window` smoke option) — grilled 2026-12-06: exactly #126's pattern, `qtbatch.py` unchanged; `setRunning` disables the 4 inputs; the one remaining `repaint()` goes; in-process CPU work holds the GIL, but pairwise2 is ≤ 0.07 s per call, so assembly's 2 s tick limit stays (fix the step if broken, don't loosen it); existing window tests wait for the batch, seven new ones; `--via-window` with `--with-failing-sample`, reporting the longest tick gap; one at a time with #158, #160, #162, #167 — `ready-for-agent` | — | ✅ closed (PR #178) |
| [#142](https://github.com/RichStanton/GRACy/issues/142) | ENA submission: run the batch off the GUI thread, as #126 does for assembly (reuses #126's worker, close handling and crash dialog; inputs disabled, no Cancel; `--via-window` smoke option) — grilled 2026-12-06: `SubmissionStopped` becomes the job's result and `batchFinished` shows today's Warning stop dialog (not the Critical crash); the password replaced by `<hidden>` before any crash or stop is shown; `guard_close` gets an optional `message` (the one `qtbatch.py` change), and ENA's warns that what's sent stays at ENA and to copy the accessions from the log first (#173); 13 inputs disabled; existing window tests wait, eight new ones; `--via-window` with `--with-failing-sample`, all three modes, sentinel in no file, terminal output or dialog; one at a time with #163, #165, #173 — `ready-for-agent` | — | ✅ closed (PR #179) |
| [#144](https://github.com/RichStanton/GRACy/issues/144) | Reads filtering deletes `*.sam`/`*.bam` and moves `<sample>*` files in the folder GRACy was started from (scratch files in the start folder; fix: the window passes a fresh **scratch folder**; found grilling #133; not yet reproduced) — grilled 2026-12-07: a fresh hidden `.scratch_readsfiltering_XXXX` inside the output folder (same filesystem, so moves stay renames; not `/tmp`); a Qt-free `utils/scratchfolder.py` context manager, wrapped round `filter_batch` in the window's job (pipeline and no-window runs unchanged); failed samples' scratch not kept (as today); reproduce first with `--via-window` from a folder of decoys, then the same run green with the decoy check kept; #152 and #160 reuse the helper — `ready-for-agent` | — | ✅ closed (PR #180) |
| [#145](https://github.com/RichStanton/GRACy/issues/145) | Read modules pair the selected files by position, not by name (renamed 2026-12-07 from "Reads filtering pairs…"; `b_1` paired with `c_1`, `c_2` dropped; found grilling #133; not yet reproduced) — grilled 2026-12-07: all four read modules (reads filtering, genotyping, SNP calling, ENA `gz`) in one PR; a shared Qt-free `readpairs.pair_reads(paths, gz=False) -> (pairs, problems)` pairs by name (marker at the end, same style), sorted, `get_prefix` unchanged; any problem (unrecognised, unpaired, two pairs for one sample) refuses the whole selection with a dialog naming the files; a red window test per module, CI unit tests, reads filtering's `--via-window` still matches — `ready-for-agent` | — | ✅ closed (PR #181) |
| [#146](https://github.com/RichStanton/GRACy/issues/146) | Reads filtering: a bad recoding table crashes the window or fails samples late (unreadable, no tab, sample missing; fix in `check_inputs`; found grilling #133) — grilled 2026-12-07: one parser `read_recoding_table(path) -> (codes, problems)` for `check_inputs` and `_read_codes`, blank lines skipped (today one ends the table); one problem listing every fault (unreadable, no tab, selected file missing, new name not a read-1 name, two samples given one name, conflicting repeats), only selected files' rows checked; red pipeline tests in CI, one window test, both no-window goldens still match — `ready-for-agent` | — | open |
| [#147](https://github.com/RichStanton/GRACy/issues/147) | Reads filtering pipeline: remove dead code held back from the #133 move (`"."` sentinel, commented code, `ok=True` vs `record_success`, repeated name lookups, whitespace) — grilled 2026-12-07: the five items plus the debug prints (`print(dataset)`, the statistics dumps, `finished`) and the window's whitespace; `== True` comparisons out of scope; both files added to #127's unused-imports guard; two commits (whitespace/comments with identical `ast.dump()`, then the rest proved by unit tests and both no-window goldens); before #161 — `ready-for-agent` | — | open |
| [#149](https://github.com/RichStanton/GRACy/issues/149) | Genotyping: the threads setting does nothing (jellyfish `-t 8`, bowtie2 one thread), and jellyfish's fixed `-s 6G` hash needs ~9.3 GB (found grilling #134) — `needs-triage` | #134 | open |
| [#150](https://github.com/RichStanton/GRACy/issues/150) | Genotyping, SNP calling and annotation: with no output folder chosen, results go to the wrong folder (renamed 2026-12-07; found grilling #134; not yet reproduced) — grilled 2026-12-07: worse than thought, SNP calling's and annotation's entries start empty and their check looks for the placeholder, so pressing Run without a folder writes to the start folder; one rule: entries start empty with placeholder text, `check_inputs` treats blank as no folder (all four pipelines), a cancelled dialog leaves the entry, Plot too; red window test per module (nothing created in the start folder), `check_inputs` tests in CI — `ready-for-agent` | — | open |
| [#151](https://github.com/RichStanton/GRACy/issues/151) | Genotyping pipeline: remove dead code held back from the #134 move (unconnected "Change DB" button, `selectInputFile`, reportlab/StringIO imports, commented code, `ok=True`, duplicated k-mer loop) — grilled 2026-12-07: the listed tidy-ups plus the dead `reads` list (every read held twice, never read) and `numSeq`, one loading loop over both files, all three files in #127's guard; "Change DB" made to work (users may supply their own database): a dialog opening in `kmerDB/`, a bare name for built-ins and a full path otherwise, the default untouched, `check_inputs` checks the file exists; three commits (AST-identical tidy-up; goldens; the chooser with red tests); before #175 — `ready-for-agent` | — | open |
| [#152](https://github.com/RichStanton/GRACy/issues/152) | Genotyping deletes `*.jf` files in the folder GRACy was started from (as #144; fix: a fresh **scratch folder**; found grilling #134) — grilled 2026-12-07: exactly #144's pattern (`scratchfolder.fresh(…, "genotyping")` round `genotype_batch` in the window's job; pipeline, Plot and no-window runs unchanged); a failed sample's partial ID card goes with the scratch folder; decoy helpers moved to `module_smoke.py`; `--via-window` reproduces first, then green on decoys and golden while its tick limit still fails (#175's, reported separately); window test like #144's — `ready-for-agent` | — | open |
| [#168](https://github.com/RichStanton/GRACy/issues/168) | Genotyping: Plot with 15 or more ID cards crashes the window (negative ring radius; PyQt5 5.9.2 aborts on an exception in a slot); found grilling #139 — `needs-triage` | — | open |
| [#175](https://github.com/RichStanton/GRACy/issues/175) | Genotyping window stalls 1–5 s during k-mer loading: the worker's pure-Python loop starves the GUI thread of the GIL, so #139's `--via-window` check fails its 2 s limit (measured: `setswitchinterval(0.001)` keeps gaps under 1 s; ~0.6 s left from GC and dict resizes, growing with reads); options: 1 ms switch, a child process, cheaper k-mer loading; found building #139 — `needs-triage` | #139 | open |
| [#155](https://github.com/RichStanton/GRACy/issues/155) | SNP calling writes `<reference>.fai` next to the user's reference, and fails every sample if that folder is read-only (fix: index a copy in the sample's temp folder; check the VCF's `##reference=` against the goldens first; found grilling #135) — `needs-triage` | #135 | open |
| [#156](https://github.com/RichStanton/GRACy/issues/156) | SNP calling pipeline: remove dead code held back from the #135 move (second `faidx`, commented `os.system` block, duplicate `print`s, `ok=True`, unused imports) — `needs-triage` | #135 | open |
| [#170](https://github.com/RichStanton/GRACy/issues/170) | SNP calling window: log lines no longer reach the terminal (the `log` callback doesn't print; missed in #135) — `ready-for-agent` | — | ✅ closed (PR #171) |
| [#158](https://github.com/RichStanton/GRACy/issues/158) | Annotation: deduplicate the per-locus refinement pass, and build the BLAST database once per genome (not 170 times); per-locus tests first (found grilling #136) — `needs-triage` | #136, #160 | open |
| [#160](https://github.com/RichStanton/GRACy/issues/160) | Annotation moves the input genome out of its folder (`glob(<genome>*)` in the start folder) and writes BLAST databases next to it (read-only input folder fails every genome); fix: a fresh **scratch folder**, `makeblastdb -out` there (found grilling #136) — `needs-triage` | #136 | open |
| [#162](https://github.com/RichStanton/GRACy/issues/162) | Annotation pipeline: remove dead code held back from the #136 move (list not cleared on reselect, `confFiles` name, `ok=True`, unused imports, commented code) — `needs-triage` | #136 | open |
| [#167](https://github.com/RichStanton/GRACy/issues/167) | Annotation: a negative-strand start-codon search that meets a stop codon skips every remaining locus for that genome (a `break` outside its own loop; kept by the #136 move and pinned by a test; not triggered by the smoke data; found in #136) — `needs-triage` | #136 | open |
| [#161](https://github.com/RichStanton/GRACy/issues/161) | Reads filtering pipeline: split `_filter_sample()` into one function per step with a `_Sample` state object, as #14 did for assembly (left as one function in #133 so the move stayed provable); goldens byte-identical; proposed after #144 and #147 — `needs-triage` | #133 | open |
| [#163](https://github.com/RichStanton/GRACy/issues/163) | ENA submission: let the user choose an output folder (today everything, including FASTQ symlinks, goes to the folder GRACy was started from; which files are results vs scratch; found grilling #137) — `needs-triage` | #137 | open |
| [#165](https://github.com/RichStanton/GRACy/issues/165) | ENA submission pipeline: remove dead code held back from the #137 move, and fix the cancelled-dialog crash (`onlyfiles[0]` on an empty list) (`time.sleep(3)`, sentinels, `ok=True`, `usN`) — `needs-triage` | #137 | open |
| [#173](https://github.com/RichStanton/GRACy/issues/173) | ENA submission: a stopped batch loses its accessions (`accessionNumbersTable.txt` is written only after the last sample; append each sample's row as it finishes); found grilling #142 — `needs-triage` | — | open |
| [#104](https://github.com/RichStanton/GRACy/issues/104) | Stage 5: remove the misleading "30 steps of joinScaffold trivial" message (dead code; found fixing #99; removed with the 3 commented-out lines, "alogrithms" typo fixed) — `ready-for-agent` | — | ✅ closed (PR #105) |
| [#110](https://github.com/RichStanton/GRACy/issues/110) | Assembly: two confs with the same `Project_name` in one batch share a folder; the second overwrites the first (found building #15; fix: `load_all` rejects the batch, naming both confs; reproduced first through the real batch, recorded on the issue; assembly `--with-failing-genome` golden matches) | — | ✅ closed (PR #115) |
| [#111](https://github.com/RichStanton/GRACy/issues/111) | Stage 5: when `joinScaffolds_careful.py`'s joined piece is too short, `joinScaffolds.py` is never tried (option (b) from the #102 grill; grilled 2026-12-06: not planned: the fallback fuses more loosely, nothing reaches the branch, and the gap is already reported. Reopen if a real `logFile.log` shows a too-short or misplaced piece) | — | ✅ closed, not planned |
| [#112](https://github.com/RichStanton/GRACy/issues/112) | Stage 5: a joined piece is spliced in without checking its ends lie in their flanks (`find` = -1 scrambles the genome; a match in a repeat copy deletes or duplicates sequence; grilled 2026-12-06: each end must be found inside its own flank, else not used and reported; keep the 1,600 bp cut-off first; `gapreport.splice` helper; **Flank** to the glossary) — coverage-gap golden matches | — | ✅ closed (PR #125) |

## Command-runner rollout (follow-ups to #12, per [ADR-0004](../decisions/ADR-0004-command-runner.md))

| # | Title | Blocked by | State |
|---|---|---|---|
| [#42](https://github.com/RichStanton/GRACy/issues/42) | Migrate assembly stage 3 (scaffolding) — `ready-for-agent` | #12 | ✅ closed (PR #53) |
| [#43](https://github.com/RichStanton/GRACy/issues/43) | Migrate assembly stage 4 (first consensus) — `ready-for-agent` | #12 | ✅ closed (PR #56) |
| [#44](https://github.com/RichStanton/GRACy/issues/44) | Migrate assembly stage 5 (refine assembly) — `ready-for-agent` | #12 | ✅ closed (PR #57) |
| [#45](https://github.com/RichStanton/GRACy/issues/45) | Migrate assembly stage 6 (final consensus) — `ready-for-agent` | #12 | ✅ closed (PR #59) |
| [#46](https://github.com/RichStanton/GRACy/issues/46) | Migrate reads filtering (verified by the #69 golden; `--with-failing-sample` failover run; dead `readsQualityCheck.py` deleted) — `ready-for-agent` | #69 | ✅ closed (PR #80) |
| [#47](https://github.com/RichStanton/GRACy/issues/47) | Migrate genotyping (verified by the #66 golden; `--with-failing-sample` failover run) — `ready-for-agent` | #66 | ✅ closed (PR #78) |
| [#48](https://github.com/RichStanton/GRACy/issues/48) | Migrate SNP calling + trimPolyN (verified by the #68 golden; `--with-failing-sample` failover run; #73 and #82 behaviour kept) — `ready-for-agent` | #68 | ✅ closed (PR #81) |
| [#49](https://github.com/RichStanton/GRACy/issues/49) | Migrate annotation + lncRNA helper (verified by the #67 golden; `--with-failing-sample` failover run; `textsort.py` for GNU-sort ties) — `ready-for-agent` | #67 | ✅ closed (PR #79) |
| [#50](https://github.com/RichStanton/GRACy/issues/50) | Migrate ENA submission (verified by the #70 golden, never contacting ENA; `--with-failing-sample` failover run; password a runner secret; #90 folded in) — `ready-for-agent` | #70 | ✅ closed (PR #93) |
| [#66](https://github.com/RichStanton/GRACy/issues/66) | Smoke test + golden: genotyping (check the ~16 GB jellyfish memory first) — `ready-for-agent` | — | ✅ closed (PR #77) |
| [#67](https://github.com/RichStanton/GRACy/issues/67) | Smoke test + golden: annotation (also provides Merlin GFF/CDS for #68) — `ready-for-agent` | — | ✅ closed (PR #71) |
| [#68](https://github.com/RichStanton/GRACy/issues/68) | Smoke test + golden: SNP calling (merlinVar vs Merlin; threads pinned, #63) — `ready-for-agent` | #67 (fixture) | ✅ closed (PR #72) |
| [#69](https://github.com/RichStanton/GRACy/issues/69) | Smoke test + golden: reads filtering (all five steps) — `ready-for-agent` | — | ✅ closed (PR #74) |
| [#70](https://github.com/RichStanton/GRACy/issues/70) | Smoke test + golden: ENA submission, never contacting ENA (stub curl/webin-cli, sentinel password, `unshare -rn`; modes test/live/existing; found #91) — `ready-for-agent` | — | ✅ closed (PR #92) |
| [#58](https://github.com/RichStanton/GRACy/issues/58) | Smoke test with deliberate gaps, to exercise stage 5 gap-closing end to end (decided in a grill session: window A closable, B left open; name lists + generator; `--coverage-gap`; known-bug note for #99) — `ready-for-agent` | #44 | ✅ closed (PR #100) |
| [#60](https://github.com/RichStanton/GRACy/issues/60) | Refactor: one per-portion consensus function (stages 4 & 6); delete dead `completeGenome.py` / `joinScaffolds_trivial.py` (done: `consensusPortion()`, -440 lines; both goldens + 4_/6_ file-by-file unchanged) — `ready-for-agent` | — | ✅ closed (PR #89) |

## Documentation

| # | Title | Blocked by | State |
|---|---|---|---|
| [#118](https://github.com/RichStanton/GRACy/issues/118) | User manual for the fork: replace the 2020 PDF with a Markdown manual in `docs/manual/`, PDF built with pandoc (tracking; decisions, chapter plan and the 2020 PDF's known drift recorded on the issue; split with `to-issues` when unblocked) — `ready-for-human` | #14, #61, and all other open issues (maintainer's choice) | open |
| [#119](https://github.com/RichStanton/GRACy/issues/119) | Use the tool's name, "Genome Reconstruction and Annotation of Cytomegalovirus" (README, CLAUDE.md, ARCHITECTURE.md; historical copies left) — `ready-for-agent` | — | ✅ closed (PR #120) |

## Status

- **2026-07-09** — backlog filed (#2–#17); toolchain installed.
  - **#2 (BUG-1)** — fixed + regression tests; **merged** ([PR #18](https://github.com/RichStanton/GRACy/pull/18)).
  - **#4 (BUG-3)** — fixed test-first + regression tests; **merged** ([PR #19](https://github.com/RichStanton/GRACy/pull/19)).
  - **#6 (BUG-5)** — fixed test-first + regression tests; **merged** ([PR #20](https://github.com/RichStanton/GRACy/pull/20)).
  - **#5 (BUG-4)** — fixed test-first + AST regression test; **merged** ([PR #21](https://github.com/RichStanton/GRACy/pull/21)).
  - **#3 (BUG-2)** — reclassified Critical → **Low** (writes to dead code; no wrong genome). Deprioritised as tidy-up.
  - **Next:** all confirmed bug hotfixes are **merged** (`master` @ `4713ba2`; 10 tests green). Block 1
    of the improvement plan resumes at **#11** (smoke test), which unlocks end-to-end verification for
    the structural items (#12–#17).
  - Progress detail in the [journal](../journal/2026-07-09.md).

- **2026-07-22** — AFK batch: five PRs opened from `master`, all left **open for review** (no self-merge).
  Held #11 (smoke test — golden output needs human validation).
  - **#23 (BUG-6)** — `QMessageBox` never imported in assembly/annotation/snpCalling; input guards
    raised `NameError` to the terminal instead of a dialog (unmasked by the #2 fix). Fixed test-first.
    [PR #24](https://github.com/RichStanton/GRACy/pull/24).
  - **#3 (BUG-2)** — `>lastPortion` record now written from `lastPortion` (dead-code twin; live pipeline
    uses `completeGenome2.py`, unaffected). Test-first. [PR #25](https://github.com/RichStanton/GRACy/pull/25).
  - **#9** — gitignore + untrack the generated `GRACy.py` launcher (stale foreign path). Verified fresh
    clone + install regenerates it. [PR #26](https://github.com/RichStanton/GRACy/pull/26).
  - **#7 + #8** — repo hygiene: removed 70 files (dead twins, `._*`/`.DS_Store`/`.bak`, Miniconda
    installers); install.sh now downloads Miniconda on demand. **Kept `webin-cli-4.2.0.jar`** (live dep).
    [PR #27](https://github.com/RichStanton/GRACy/pull/27).
  - **#10** — `>null`→`/dev/null` (124× in live files), log/UI typos, fork README upstream link.
    [PR #28](https://github.com/RichStanton/GRACy/pull/28). ⚠️ Overlaps pre-existing
    [PR #22](https://github.com/RichStanton/GRACy/pull/22) (`nightcityblade`) which also closes #10 and
    conflicts with #27 — maintainer to pick one.
  - **Ordering note:** #27 deletes files that #22 edits; #28 was scoped to live files to compose with #27.

- **2026-07-23** — AFK batch **merged** (squash) by user request: PRs #24, #25, #26, #27, #28 all landed;
  issues #23, #3, #9, #8, #7, #10 auto-closed. `master` @ `7bd5e80`; **14 tests green**. #27 needed a
  one-line `.gitignore` conflict resolved (kept both the #7/#8 junk patterns and the #9 `GRACy.py`
  entry). Housekeeping: gitignored + removed stale install byproducts (`installation.log`, `condaList`,
  `src/installation.log`).
  - **`ready-for-agent` now clear except #11** (smoke test — still held; needs a maintainer-blessed
    golden output). Everything after is `ready-for-human` (#12–#17).
  - ⚠️ **Community PR #22** (`nightcityblade`, also closed #10) is now redundant/conflicting since #28
    landed — maintainer should close it.

- **2026-07-23 (later)** — **fresh-clone install regression fixed** (not a pre-filed issue; caught by
  user testing feedback). #7/#8's switch to `Miniconda3-latest` broke a clean install two ways:
  conda's Terms-of-Service gate on the default channels, and a Python-3.14 base that made the
  version-pinned bio tools unsolvable. Fixed by pinning the download to `Miniconda3-py37_23.1.0`
  (conda 23.1.0 / Py3.7) — no tool-version changes. Verified by a full 25-tool sequential reinstall
  (30/30, 0 failures, 0 ToS gates). **Merged** ([PR #29](https://github.com/RichStanton/GRACy/pull/29),
  squash) by user request; recorded in [ADR-0001](../decisions/ADR-0001-pin-miniconda3-py37.md) and
  [delivery summary](2026-07-23-install-toolchain-fix.md). Also added the project `tester` subagent.
  - This **unblocks the fresh-clone toolchain install** that **#11** (smoke test) depends on; #11 still
    held pending a maintainer-blessed golden dataset.
  - **Deferred:** a central testing-home layout (`tests/harness/`, `tests/expected/`, gitignored
    `tests/_results/`) — proposed, awaiting maintainer sign-off.

- **2026-07-23 (session 3)** — **#11 smoke harness built; it proved the toolchain doesn't run
  end-to-end on WSL2.** Three PRs opened from `master`, all **open for review** (no self-merge):
  - **#11** — end-to-end assembly smoke harness (`tests/harness/smoke_assembly.{py,sh}`, drives the
    real pipeline offscreen) + fast unit guard (16→26 tests). [PR #32](https://github.com/RichStanton/GRACy/pull/32).
    **Golden deferred** — can't complete an assembly here (see #30).
  - **libgomp fix** — khmer couldn't import (`libgomp.so.1` missing) → de novo silently emptied.
    Install libgomp before khmer. [PR #31](https://github.com/RichStanton/GRACy/pull/31). Sibling to #29.
  - **toolchain runnability sweep** — `tests/harness/verify_toolchain.sh` (companion to
    `verify_install.sh`): 33 tools load ok + the two walls. [PR #34](https://github.com/RichStanton/GRACy/pull/34).
  - **New bugs filed** (both `ready-for-human`): **#30** SPAdes 3.12 segfaults on WSL2 (blocks the #11
    golden); **#33** varscan silently no-ops without system java on PATH (SNP calling).
  - **CI** workflow written but unpushable (PAT lacks `workflow` scope) — YAML in PR #32's body.
  - **#11 golden** needs a working Linux/HPC env (or a SPAdes upgrade) — end-to-end verification of the
    structural phase (#12–#17) is gated on that. Detail in the [journal](../journal/2026-07-23.md).

- **2026-07-24 / 27** — toolchain-runnability batch **merged** (squash): PRs #31 (libgomp for khmer),
  #32 (#11 smoke harness), #34 (toolchain sweep), #35 (**#30**: SPAdes 4.2.0 in its own env,
  [ADR-0002](../decisions/ADR-0002-spades-dedicated-env.md)), #36 (**#33**: GRACy puts its conda bins on
  `PATH`). Issues #30 and #33 auto-closed. First complete end-to-end run on WSL2. Detail in the
  [journal](../journal/2026-07-25.md) and [delivery summary](2026-07-25-toolchain-runnability.md).

- **2026-11-28** — **#11 finished; assembly made reproducible.** Detail in the [journal](../journal/2026-11-28.md).
  - **Jellyfish memory:** kept upstream's `-s 1G` and gave WSL more memory instead of shrinking the table
    ([ADR-0003](../decisions/ADR-0003-keep-jellyfish-1g-require-ram.md)). An assembly peaks at ~9 GB.
  - **#37 (BUG-9)**, new: stage-1 mate pairing wrote reads in random `set` order, so the same input gave a
    different genome from run to run (235,645 vs 235,150 bp). Fixed test-first. **Merged**
    ([PR #38](https://github.com/RichStanton/GRACy/pull/38)). Two runs after the fix are byte-identical
    through stage 5 and give the same genome.
  - **#11 golden** approved: `length=235645 bp N=0 sha256=3c380996…018c` (the Merlin reference minus
    base 1). **Merged** ([PR #39](https://github.com/RichStanton/GRACy/pull/39)).
  - **CI**: fast `unittest` suite on push/PR (Python 3.7, ubuntu-22.04, Biopython 1.76). **Merged**
    ([PR #40](https://github.com/RichStanton/GRACy/pull/40)); green on `master`.
  - **#11 closed**, with its CI criterion revised by maintainer decision: the smoke test + golden check
    run manually, not in CI (it needs the full toolchain and ~9 GB of RAM).
  - **Harness run-dir fixes** (relative `--run-dir` failed; the default reused a shared folder):
    **Merged** ([PR #41](https://github.com/RichStanton/GRACy/pull/41)).
  - `master` @ `e681907`; **43 tests green**. Open issues: only the structural `ready-for-human` items
    (#12–#17).
  - **#12 design agreed** in a grill session with the maintainer → [ADR-0004](../decisions/ADR-0004-command-runner.md)
    (fail loudly; per-sample failover with `FAILED` marker + `batch_summary.txt`; argument lists only,
    `run_pipeline()` for pipes; tool→env table; two-level logging; assembly stages 1–2 first). #12
    relabelled **`ready-for-agent`**; #16 rescoped. Follow-ups filed: **#42–#45** (assembly stages 3–6,
    `ready-for-agent`) and **#46–#50** (the other five modules, `ready-for-human`: none has an
    end-to-end test, so verification must be agreed first). ARCHITECTURE.md gained a glossary
    (sample / genome / batch), and its config-parsing section was corrected.
  - **#12 built and merged** ([PR #51](https://github.com/RichStanton/GRACy/pull/51)): `toolrunner.py` +
    `batch.py`; assembly stages 1–2 and their helpers migrated; per-sample failover with `FAILED` marker
    and `batch_summary.txt`; harness `--with-failing-genome`. Golden and failover runs both pass;
    76 tests. Found **#52** (prinseq exits 0 on bad input). Next: #42 (stage 3).
- **2026-11-29** — **assembly stages 3–5 migrated** to the command runner and merged: #42 ([PR #53](https://github.com/RichStanton/GRACy/pull/53)),
  #43 ([PR #56](https://github.com/RichStanton/GRACy/pull/56)), #44 ([PR #57](https://github.com/RichStanton/GRACy/pull/57)).
  Fixed along the way: `scaffold_builder.py` hid every error behind a bare `except:` (exit 0);
  `gapPrediction.py` mixed samtools warnings into BAM/coverage files. **#54** (`tabix -f`) merged
  as hardening ([PR #55](https://github.com/RichStanton/GRACy/pull/55)); its first, overstated impact claim was corrected on the issue.
  **Second golden** added: `--variant-reads` + `tests/expected/smoke_assembly_var.fingerprint`
  (merlinVar, ~3,900 SNPs vs Merlin; the only run that exercises variant calling/consensus).
  Filed **#58** (coverage-gap dataset: stage 5 gap-joining has no end-to-end coverage).
  `master` @ `e3b1aa1`; 93 tests. Next: **#45** (stage 6, ~84 calls).
  - **#45 merged** ([PR #59](https://github.com/RichStanton/GRACy/pull/59)): stage 6 + `completeGenome2.py`. **The assembly module
    is fully on the command runner**: `assemblyQt.py` has no `os.system` calls; a guard test keeps all six
    stages that way. Both goldens pass. Not covered end to end: stage 5 gap-joining and stage 6 end-gap
    GapFiller (#58). Dead helpers still holding `os.system`: `completeGenome.py`, `joinScaffolds_trivial.py`.
    `master` @ `60d8321`; 94 tests. Next: #46–#50 (other modules; each needs a verification approach).
  - **#17 designed** in a grill session → [ADR-0005](../decisions/ADR-0005-replace-python2-env-with-condalegacy.md): replace `conda2` with a
    dedicated Py 3.6 `condaLegacy`, every version held except Ragout 2.2 → 2.3; faithful port of
    `scaffold_builder.py` (byte-identical vs Py2); `compare_legacy_env.sh`; golden bar agreed in advance
    (Merlin 0 subs/indels; merlinVar same SNP set outside repeat regions); two PRs. #17 → `ready-for-agent`.
    Filed **#60** (consensus refactor + dead helpers) and **#61** (step 2: supported Python + current versions).
  - **#17 done**: no Python 2 left. PR #62 ported `scaffold_builder.py` (byte-identical to the Py2
    original); PR #64 replaced `conda2` with `condaLegacy` (Py 3.6, exact pins solved; bcftools,
    mummer, ragout 2.2→2.3 identical; lofreq identical after a one-line install-time patch of its own
    wrapper). Both goldens unchanged with `conda2` hidden; fresh install PASS=37 FAIL=0. Filed **#63**
    (call-parallel threshold depends on thread count; pre-existing). `master` @ `6bee4eb`; 109 tests.
- **2026-12-05** — **smoke tests before the module migrations:** each of #46–#50 is now blocked by a
  smoke-test + golden issue recorded on today's code: **#66** genotyping, **#67** annotation, **#68** SNP
  calling, **#69** reads filtering, **#70** ENA submission (no network; `ready-for-human`: how to
  intercept `java`). Shared approach: drive the real Qt module offscreen like `smoke_assembly.py`,
  multi-file fingerprint golden, determinism check, biological sanity check.
  - **#67 merged** ([PR #71](https://github.com/RichStanton/GRACy/pull/71)): annotation smoke test + golden (`tests/expected/smoke_annotation.manifest`,
    order-independent; Merlin internal stops exactly {UL128}, confirmed by the maintainer), shared
    driver `tests/harness/module_smoke.py`, and the Merlin GFF + CDS fixture for #68
    (`tests/fixtures/snpcalling/`). #49 is now unblocked. `master` @ `d5fc22d`; 129 tests.
  - **#68 merged** ([PR #72](https://github.com/RichStanton/GRACy/pull/72)): SNP-calling smoke test + golden (`tests/expected/smoke_snpcalling.manifest`;
    merlin 0 SNVs, merlinVar 3,893/3,893 of a nucmer truth set; threads pinned at 4). #48 is now
    unblocked. Found **#73** (the SNP table never reaches the output folder). `master` @ `bded834`; 139 tests.
- **2026-12-05 / 06** — **the command-runner rollout is complete** (#46–#50, launcher #16; no `os.system`
  left), with a smoke test + golden per module first (#66–#70). Also merged: #13, #15, #52, #58, #60,
  #65, #73/#82, #75, #76, #86 (ADR-0006), #91, #96, #99, #102, #104 and #108 (high-DPI scaling,
  PR #114) and #110 (duplicate `Project_name`, PR #115). #63 was closed as not reproducible. #103 (gaps near a genome end reported, PR #117) merged. #112 (a joined piece is spliced only if its ends lie in their flanks, PR #125) merged. #111 closed as not planned. #123 (samples with warnings in the batch summary, PR #130) merged. #14 (headless assembly pipeline, PR #131) merged. #129 (intermediate files removed, PR #143) merged. #127 (dead code, unused imports, stage 1's sleeps; PR #148) merged. #126 (assembly batch off the GUI thread, PR #153) merged. #128 (`logFile.log` text, PR #154) merged. #132 (stage 1 with filtering off, PR #157) merged. #133 (reads filtering headless, PR #159) merged. #134 (genotyping headless, PR #164) merged. #135 (SNP calling headless, PR #166) merged. #136 (annotation headless, PR #169) merged. #170 (SNP calling window's log prints again, PR #171) merged. #137 (ENA submission headless, PR #172) merged: every module's pipeline now runs without its window. #138 (reads filtering batch off the GUI thread, PR #174) merged. #139 (genotyping batch off the GUI thread, PR #176) merged; its window still stalls (#175). #140 (SNP calling batch off the GUI thread, PR #177) merged. #141 (annotation batch off the GUI thread, PR #178) merged. #142 (ENA submission batch off the GUI thread, PR #179) merged: every module window now runs its batch off the GUI thread. Triage needed: #122, #134–#142.
  Detail in the journal: [2026-12-05/06](../journal/2026-12-06.md), [2026-12-07](../journal/2026-12-07.md).
  - **Manual:** decided the 2020 PDF is replaced by a Markdown manual for this fork (#118, tracking,
    held until the open issues are done); tool name fixed in the docs (#119, PR #120, merged).
  - **#106** (remove `qualityFiltering.conf`): merged (PR #121); both assembly goldens unchanged.
  - **#116** grilled: `ready-for-agent`, decisions on the issue; new glossary term **missing end**. Follow-ups filed: #122 (stage 6 end rebuild with the fill reads), #123 (warnings in the batch summary).
  - **#116** (missing genome end reported): merged (PR #124); all three assembly goldens unchanged, new `--missing-end` golden (two identical runs).
  - **#126** grilled: `ready-for-agent`, decisions on the issue; unblocked now #14 is merged.
  - **#129** grilled: `ready-for-agent` (still blocked by #14), decisions on the issue.
  - **#14** grilled: `ready-for-agent`, decisions on the issue and in ADR-0007; glossary gains **Batch folder** and **Run settings**. Follow-ups filed: #126 (QThread), #127 (dead code), #128 (`logFile.log` text), #129 (keep intermediate files).
  - **#14** (headless assembly pipeline, `utils/assemblypipeline.py`): merged (PR #131); all five assembly smoke runs match their goldens, the pipeline is tested in CI without Qt. Found and filed #132 (stage 1 with filtering off can end in the wrong folder).
  - **#128** grilled: `ready-for-agent`, decisions on the issue; start after #129 merges.
  - **#132** grilled: `ready-for-agent`, decisions on the issue; start after #129 merges.
  - **#126** (assembly batch off the GUI thread, `utils/qtbatch.py`): merged (PR #153); the failing-genome batch through the real window matches the plain golden, new `--via-window` smoke option.
  - **#128** (assembly `logFile.log` text): merged (PR #154); lines no longer run together, no "Now exiting"; coverage-gap and plain goldens unchanged; every smoke run checks the stage time lines.
  - **#132** (stage 1 with filtering off): merged (PR #157); a re-run reuses `1_cleanReads/`, a first run fills it by path, stage 1 never changes folder; one Casava-name rule; plain golden unchanged, one-off Casava filtering-off run completed.
  - **#133** (reads filtering headless, `utils/readsfilteringpipeline.py`, `readpairs.py`, `coverageplot.py`): merged (PR #159); both reads-filtering goldens byte-identical, plots included; pipeline tested in CI without Qt. Filed #161 (split the sample function into steps).
  - **#137** (ENA submission headless, `utils/dbsubmissionpipeline.py`): merged (PR #172); both smoke modes byte-identical offline, password in no file; `SubmissionStopped` for the two pre-loop stops; accessions fresh per run (the one behaviour change); `readpairs.get_prefix(gz=True)`. The last of #133–#137.
  - **#138** (reads filtering off the GUI thread): merged (PR #174); #126's `qtbatch` pattern, `qtbatch.py` unchanged; `--via-window` smoke option; all three smoke modes match the golden, the window's longest pause 0.17 s. Real-display check waiting on the maintainer.
  - **#139** (genotyping off the GUI thread): merged (PR #176); the same pattern, Plot disabled during a batch and left on the GUI thread; both no-window goldens match (`-s 100M` wrapper); `--via-window` matches the golden and says 2 of 3 but **fails its 2 s tick limit** (3.8 s, 4.8 s): GIL starvation during k-mer loading, filed as #175 (shipped as is, the maintainer's call). Also noted on #152: a failed sample's partial ID card is left in the start folder.
  - **#140** (SNP calling off the GUI thread): merged (PR #177); the same pattern, 13 inputs disabled, `showLine` prints (#170); `--via-window` (failing sample, dedup on) plus plain, `--no-dedup` and failing-sample all match their goldens; the window's longest pause 0.05 s (the work is in external tools, which release the GIL). Real-display check waiting on the maintainer.
  - **#141** (annotation off the GUI thread): merged (PR #178); the same pattern, 4 inputs disabled; `--via-window` (failing sample) plus plain and failing-sample all match the golden; the window's longest pause 0.06 s over a 609 s batch, so annotation's in-process work (pairwise2's C extension, GFF refinement) doesn't starve the GUI thread (decision 2's evidence; unlike genotyping, #175). Real-display check waiting on the maintainer.
  - **#142** (ENA submission off the GUI thread): merged (PR #179); `qtbatch.guard_close` gained an optional message (the series' one `qtbatch` change), used for ENA's longer close refusal; a `SubmissionStopped` comes back as a result and keeps today's Warning; the run's password shows as `<hidden>` in a stop or crash; `--via-window` runs all three modes (no network, stubs): golden matches, 2 of 3 per mode, longest gap 0.05 s, the sentinel in no file, terminal output or dialog. The harness now measures gaps from Submit to the dialog (`existing` finishes within a tick). The last of #138–#142. Real-display check waiting on the maintainer.
  - **#144** (reads filtering's scratch files in the start folder): merged (PR #180); each window batch works in a fresh `.scratch_readsfiltering_XXXX` inside the output folder (new Qt-free `utils/scratchfolder.py`, which #152 and #160 reuse), removed on a finish or a crash; reproduced first (`--via-window` from a folder of decoys: three deleted, one moved), then all three smoke modes match the golden with every decoy intact.
  - **#145** (pair the chosen read files by name): merged (PR #181); one Qt-free `readpairs.pair_reads` used by all four read windows, any unpairable file or duplicate sample refuses the whole selection; reproduced first in each window; reads filtering's `--via-window` now picks its files through the window's file dialog (`summaryTable.txt` compared in sample-column order, golden unchanged) and matches the golden.
  - **#136** (annotation headless, `utils/annotationpipeline.py`): merged (PR #169); both annotation goldens byte-identical; split along the five stages, the locus body moved whole; one master `break` ends the loop over the loci (kept, pinned; filed #167). Also filed #170 (SNP calling window's log doesn't print, missed in #135): merged (PR #171).
  - **#135** (SNP calling headless, `utils/snpcallingpipeline.py`): merged (PR #166); all three SNP-calling goldens byte-identical; moved code proved identical to master's after the eight agreed substitutions; pipeline tested in CI without Qt.
  - **#134** (genotyping headless, `utils/genotypingpipeline.py`, `genotypeplot.py`): merged (PR #164); both genotyping goldens byte-identical with jellyfish `-s 100M` (a scratch wrapper; stock `-s 6G` runs out of memory on the dev box, measured on #149); pipeline tested in CI without Qt.
  - **#129** ("Leave intermediate files: No" removes a completed sample's intermediate files, keep-list in `utils/intermediates.py`): merged (PR #143); all five assembly smoke runs match their goldens, `No` leaves 138 MB of ~1 GB on the plain run. Decided in review: removal is best effort (a file that can't be removed is a warning, not a failure).
  - **Every other module to follow #14:** filed #133–#137 (headless pipeline, one per module) and #138–#142 (off the GUI thread, each after its headless issue and #126). #126's decision 6 changed: threading is no longer part of the headless issues (comment on #126).
  - **#133** grilled: `ready-for-agent`, decisions on the issue; glossary: **Batch folder** widened, **Scratch folder** added. Follow-ups filed: #144 (scratch files in the start folder, bug), #145 (pairing), #146 (recoding table), #147 (dead code).
  - **#127** (dead code, 17 unused window imports, whitespace, stage 1's two `sleep`s): merged (PR #148); pipeline AST identical to master's, all four assembly goldens unchanged; new guard `tests/test_no_unused_imports.py`.
  - **#134** grilled: `ready-for-agent`, decisions on the issue; #133 updated (`get_prefix` in a shared `utils/readpairs.py`); glossary: **Sample** widened, **ID card** added; `ARCHITECTURE.md`'s genotyping section rewritten. Follow-ups filed: #149 (threads, jellyfish memory), #150 (`No folder selected`), #151 (dead code), #152 (`*.jf` deleted in the start folder).
  - **#135** grilled: `ready-for-agent`, decisions on the issue. Follow-ups filed: #155 (`.fai` beside the user's reference), #156 (dead code); the `""` output-folder gap added to #150.
  - **#136** grilled: `ready-for-agent`, decisions on the issue; glossary: **Batch** and **Genome** cover annotation's genome batches. Follow-ups filed: #158 (locus dedup, BLAST database once), #160 (input genome moved, BLAST databases beside it), #162 (dead code); the `""` output-folder gap added to #150.
  - **#137** grilled: `ready-for-agent`, decisions on the issue; glossary: **Accession** and **Test submission** added. Follow-ups filed: #163 (output folder), #165 (dead code, cancelled-dialog crash). All five headless issues (#133–#137) are now grilled.
  - **#138** grilled: `ready-for-agent`, decisions on the issue; reuses #126's `qtbatch.py` unchanged; `--via-window` smoke option for reads filtering. No glossary change, no ADR.
  - **#139** grilled: `ready-for-agent`, decisions on the issue; `qtbatch.py` unchanged; Plot stays on the GUI thread; `--via-window` runs on the dev box through the `-s 100M` wrapper. Follow-up filed: #168 (Plot crashes with 15+ ID cards). No glossary change, no ADR.
  - **#140** grilled: `ready-for-agent`, decisions on the issue; `qtbatch.py` unchanged; the window's log now prints to the terminal too; `--via-window` smoke option for SNP calling. No glossary change, no ADR.
  - **#141** grilled: `ready-for-agent`, decisions on the issue; `qtbatch.py` unchanged; the 2 s tick limit holds for annotation's in-process work; `--via-window` smoke option for annotation. #140's issue and row corrected: #170 already restored printing. No glossary change, no ADR.
  - **#142** grilled: `ready-for-agent`, decisions on the issue; `guard_close` gets an optional message; stops shown as today's Warning, the password hidden in crash reports. Follow-up filed: #173 (accession table written as each sample finishes). All five threading issues (#138–#142) are now grilled. No glossary change, no ADR.
  - **#144** grilled (2026-12-07): `ready-for-agent`, decisions on the issue; the scratch folder goes inside the output folder, made and removed by a new `utils/scratchfolder.py`; #152 and #160 commented with the same pattern. No glossary change, no ADR.
  - **#145** grilled (2026-12-07): `ready-for-agent`, renamed (all four read modules), decisions on the issue; one shared `readpairs.pair_reads`; a bad selection is refused whole. No glossary change, no ADR.
  - **#146** grilled (2026-12-07): `ready-for-agent`, decisions on the issue; three more faults found (blank line ends the table, a new name that isn't a read-1 name, two samples given one name). No glossary change, no ADR.
  - **#147** grilled (2026-12-07): `ready-for-agent`, decisions on the issue; the debug prints added to the scope; #127's guard extended to both files. No glossary change, no ADR.
  - **#150** grilled (2026-12-07): `ready-for-agent`, renamed (genotyping, SNP calling, annotation), decisions on the issue; SNP calling and annotation write to the start folder whenever no folder is chosen. No glossary change, no ADR.
  - **#151** grilled (2026-12-07): `ready-for-agent`, decisions on the issue; "Change DB" connected, so a user's own k-mer database can be anywhere; #175 commented (build #151 first). Glossary: **K-mer database** added. No ADR.
  - **#152** grilled (2026-12-07): `ready-for-agent`, decisions on the issue; #144's pattern, with the decoy helpers shared in `module_smoke.py`; the tick limit's failure stays #175's. No glossary change, no ADR.
