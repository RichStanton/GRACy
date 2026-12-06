# ADR-0007: Run the assembly pipeline headless, behind a small interface the GUI calls

- **Status:** accepted
- **Date:** 2026-12-06
- **Issue:** #14 (decisions recorded on the issue, 2026-12-06)

## Context

The whole assembly pipeline lived inside the Qt window. `Ui_Form.performAssembly` was about 750
lines:
- it read threads, memory and "keep intermediate files" from the window's dropdowns;
- it reported progress by appending to the on-screen log;
- it found the installation directory through a module global;
- it returned nothing.

The only way to run it was through the window, so the smoke harness had to build a `QApplication`,
set the dropdowns and patch the end-of-batch dialog. CI, which has no PyQt5, couldn't test any of it.
A script on an HPC node couldn't run a batch without a display server.

## Decision

The pipeline moves to `src/scripts/utils/assemblypipeline.py`, which never imports Qt. Its
interface is:

- `assemble_batch(confs, settings, log=print, on_sample=None) -> [SampleResult]`
  - runs every sample in turn
  - turns a sample's failure into its FAILED marker and an `ok=False` result
  - writes `batch_summary.txt` to the **batch folder**
- `assemble_sample(conf, settings, log=print) -> SampleResult`
  - runs one sample
  - raises if the sample fails
  - otherwise returns its warnings and `genome`: the path of the genome delivered in this run, or
    `None` when stage 6 is off
- `RunSettings`: a frozen dataclass holding the **run settings** (`threads`, `memory_gb`,
  `keep_intermediate`) plus `installation_directory` and `batch_dir`.
- `AssemblyConfig` gains `source_path`, the conf's path; each sample folder gets a copy of its conf.
- `log` takes one line of text: progress, sample failures and what used to be `print()`ed.
  `on_sample(conf)` reports which sample is starting.
- Loading confs (`assemblyconf.load_all`) stays with the caller, so each caller reports a
  `ConfigError` in its own way.

The GUI becomes a thin adapter. It builds `RunSettings` from its dropdowns, passes callbacks that
append to its log and mark the current conf, and shows the summary dialog from the returned
results. The smoke harness calls `assemble_batch` directly.

How it was built:
- **Moved, not rewritten.** Each stage became one private function. The only edits were the ones
  the move forced, so all four assembly goldens stay byte-identical. Tidy-ups were held back:
  #127 (dead code), #128 (`logFile.log` text) and #129 ("keep intermediate files" covers only
  stage 3).
- **The stages still change directory.** `assemble_sample` changes into the batch folder and then
  the sample folder. Both functions restore the caller's working directory when they return,
  whether the run succeeded or failed.
- **The GUI stays blocking**, as before; it repaints after each log line.

## Why

- **Two levels, not one function per sample:** the per-sample failover, the FAILED markers and the
  summary are pipeline behaviour (ADR-0004). If they had stayed in the GUI, every headless caller
  would have to rebuild them.
- **`RunSettings` separate from `AssemblyConfig`:** a conf describes one sample, while threads and
  memory belong to the machine and the run. Making `batch_dir` explicit replaces the hidden rule
  that the batch folder is the first conf's folder; the GUI still applies that rule.
- **A plain callback, not a reporter object or `logging`:** there are only three kinds of message,
  and the GUI needs no handler class.
- **Blocking GUI and `chdir`s kept:** moving the run to a thread or to absolute paths changes
  behaviour. Each is its own issue (#126 for the thread), so a golden mismatch in #14 can only
  mean the move went wrong.

## Consequences

- The pipeline can be tested in CI without Qt or the toolchain, as far as the input check.
- Any other module made headless later (reads filtering, genotyping, SNP calling, annotation)
  should follow this shape: a Qt-free `<module>pipeline.py` with batch and sample functions, run
  settings separate from the conf, `log` and `on_sample` callbacks, and `SampleResult`s back. Either
  follow it, or record why not in a new ADR.
- #126 (QThread) calls `assemble_batch` from a worker thread. The `chdir`s change the
  process-wide working directory, so that worker must be the only thing running in the process
  while a batch runs, or the `chdir`s must go first.
- Tests that checked pipeline code in `assemblyQt.py` now check `assemblypipeline.py`.
