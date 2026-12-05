# ADR-0004 — Command runner: fail loudly, fail over per sample, no shell

- **Status:** accepted
- **Date:** 2026-11-28
- **Issue:** #12 (design agreed in a maintainer grill session, 2026-11-28)

## Context

GRACy runs its ~25 bundled tools through about 556 `os.system(...)` calls (305 of them bundled
tools; the rest `mkdir`/`mv`/`cp`/`rm`/`ln`). `os.system` discards the exit code, so a failed step
continues silently and can produce plausible but wrong output. This project hit it twice: varscan
exiting 127 without `java` (#33), and khmer unable to load `libgomp` (PR #31). The only existing
failure handling is "check an expected file exists, else builtin `exit()`", which closes the app.

Facts that shaped the design:
- Every module runs a **batch** of **samples** (see the ARCHITECTURE.md glossary) in a loop on the
  GUI thread. Assembly moves between folders with relative `os.chdir("../")` throughout its stages.
- Of the 305 tool calls: ~124 plain, ~106 silenced with `> /dev/null 2>&1`, ~69 send stdout to a
  file, ~26 pipes, ~9 `&&`/`;` chains, ~2 globs.
- Many steps run a helper script (`python3 helper.py`) that runs the real tool with its own
  `os.system`, so a failing tool inside a helper still returns 0 to the caller.
- Tools live in three conda envs that don't overlap except for `python`: `src/conda` (Py 3.7, most
  tools), `src/conda2` (Py 2.7: ragout, nucmer, show-coords, bcftools, lofreq),
  `src/condaSpades` (SPAdes, [ADR-0002](ADR-0002-spades-dedicated-env.md)). One Py2 helper,
  `scaffold_builder.py`, calls a tool.
- Assembly stage switches in the `.conf` let a re-run reuse an earlier stage's folder, which acts
  as a resume feature.

## Decision

A module `src/scripts/utils/toolrunner.py` (Python 3.7; reuses `toolpath.py`) provides `run()`,
`run_pipeline()` and `ToolError`, used like this:

1. **Failure raises.** A non-zero exit raises `ToolError` (tool, full command, exit code, stderr
   tail). Never log-and-continue; never exit the app.
2. **Per-sample failover.** Each module's per-sample loop body catches **any exception** (not only
   `ToolError`): the sample is marked failed and the batch continues with the next sample. Errors
   outside the loop stop the action; the app stays open. `KeyboardInterrupt` and `SystemExit` are
   never caught. Each iteration starts by **resetting the working directory** and ends by closing
   that sample's logs, so a failure partway through a stage can't leak into the next sample.
3. **Reporting.** No dialogs during a batch, because modal dialogs would halt an unattended batch.
   At the end, one summary dialog ("8 of 10 samples completed. Failed: …"), also written to
   `batch_summary.txt` in the batch's working folder.
4. **Failed sample's files.** Kept in full for diagnosis (no "intermediate files: No" deletion for a
   failed sample). A `FAILED` marker file in the sample folder records the stage, tool and exit code
   (or error type and message). No final `<Project_name>_genome.fasta` is produced. Checking the
   marker on re-run is **out of scope** (possible follow-up).
5. **No shell.** Argument lists only: `run("samtools", "view", "-bS", sam, stdout=bam)`, with
   optional `stdout=`/`stdin=` files. stderr is always captured. Pipes use
   `run_pipeline([...], [...], stdout=...)`, which checks **every** stage's exit code. Chains become
   consecutive `run()` calls; globs use `glob`. No general shell escape hatch; add a narrow one
   (with `pipefail` and `shlex.quote`) only if a migration needs it.
6. **Tool resolution by table.** The runner maps each tool name to its env (default `src/conda`;
   e.g. `bcftools` → `conda2`, `spades.py` → `condaSpades` python + `spades.py`). Interpreters are
   named explicitly: `python3`, `python2`. Unknown names fail immediately; a binary missing from disk
   raises `ToolError` ("not installed at <path>").
7. **Helpers propagate failure.** Helper scripts use `run()` internally, so an uncaught `ToolError`
   exits the helper with 1 and the outer `run()` raises. `scaffold_builder.py` (Py2) instead gets
   `if os.system(...) != 0: sys.exit(1)` when stage 3 is migrated; #17 removes the exception.
8. **Logging, two levels.** `logFile.log` (existing, per sample) gets one line per tool run (time,
   OK/FAILED, tool, duration) plus the error block on failure. A new per-sample `tools.log` gets
   every run's full command and complete stdout/stderr. The caller supplies the log destination.
9. **Non-tool calls.** In migrated code, `mkdir`/`mv`/`cp`/`ln`/`rm` become Python stdlib calls;
   `rm -f` keeps its "ignore missing files" behaviour.
10. **Rollout.** #12 builds the runner and migrates assembly **stages 1–2 with their helpers**, plus
    the batch machinery in `performAssembly`. Later assembly stages and the other modules are
    separate issues, one PR each, each checked against the golden smoke test where one exists.

## Why

- **(1) over log-and-continue:** continuing is the "plausible but wrong output" failure this exists
  to remove. **Over exiting:** `exit()` loses GUI state and reports only to a terminal the user may
  not see.
- **(2) catch any exception:** the maintainer's requirement is that one bad sample never stops a
  batch, whatever the cause. Catching only `ToolError` would let one malformed conf stop an
  overnight run.
- **(3) end-of-batch summary:** per-failure dialogs would block, which defeats (2). The file serves
  HPC users without a visible GUI.
- **(4) keep files:** evidence beats tidiness. The partial-stage reuse risk only arises if a user
  disables the very stage the marker and summary name as failed.
- **(5) no shell over shell strings:** about 90% of calls need nothing beyond "run, maybe send
  stdout to a file". Only a per-stage pipe check catches a failing first stage (a shell pipe reports
  the last stage). Each call site is touched once, which also makes it injection-safe, so this
  absorbs most of #16 instead of needing a second pass.
- **(6) table over caller-named env:** env moves (#17, ADR-0002-style upgrades) become one-line
  changes. **Over search order:** search silently picks the wrong version if a tool ever lands in
  two envs.
- **(7)/(Py 3.7 only):** a Py2/3-compatible runner would constrain every line for one call site
  that #17 deletes.
- **(10) stages 1–2 first:** it's the smallest slice that exercises the whole design under the
  golden test, including a nested helper, SPAdes via the table, and khmer, the step PR #31 found
  failing silently.

## Consequences

- #12's PR must include: fast unit tests for `run()`/`run_pipeline()` with real commands, no mocks
  (exit 0, exit 1 with exit code and stderr tail, missing binary, unknown tool, stdout to file, a
  pipe whose *first* stage fails), plus the batch-summary writer; and a heavy harness mode
  `--with-failing-genome` (a two-sample batch where sample 1 has a **truncated FASTQ**): sample 1
  is `FAILED` at stage 1 with no genome, sample 2 **matches the golden**, and the summary says
  1 of 2. If prinseq exits 0 on truncated input, that's a finding to report, and another real
  failure is used instead.
- The golden smoke test must pass unchanged after every migration PR.
- #16 shrinks to calls not yet migrated, plus any narrow shell escape hatch.
- The GUI still freezes during a run, and there's no Cancel button. That's **#14**, not this
  runner.
- Logs grow (`tools.log`); nothing is silenced any more.

## Addendum — 2026-12-05: stderr failure patterns for tools that exit 0 on error (#52)

**Finding.** prinseq-lite 0.20.4 ends every error with an explicit `exit(0)` (its `printError`
routine). That isn't documented, and 0.20.4 is the last release. On a FASTQ with a malformed record
part-way through, it prints `ERROR: The number of bases and quality scores are not the same …` to
stderr, **keeps only the reads before that record**, and exits 0. Decision 1 ("a non-zero exit
raises") couldn't see that, so assembly stage 1 carried on with a silently reduced read set.

PRINSEQ++ 1.2.4, the maintained rewrite, was checked as an alternative and is no better: it exits 0
and keeps a read whose quality line is shorter than its sequence, and it segfaults on non-FASTQ
input.

**Decision.** `toolrunner.STDERR_FAILURES` maps a tool name to a regex that marks a failure in its
stderr. A matching stage raises `ToolError` even with exit 0. The error carries the matched line as
`stderr_failure`: the summary says "<tool> reported an error (exit 0)", and the marker shows the
line. It's checked for every stage of `run()` and `run_pipeline()`.
- **Kept narrow:** only tools known to exit 0 on failure are listed. Today that's `prinseq-lite.pl`,
  with `^ERROR:` at the start of a line. Exit codes stay the rule for everything else, so ordinary
  stderr chatter can never fail a run.

**Limit.** A file cut off exactly at a line break makes prinseq drop the incomplete last record
**without** an `ERROR:` line. No stderr check can see that. An input-structure check before processing
is the follow-up for that case: #86.

## Addendum — 2026-12-05: secrets, and an external service (#50, ENA submission)

**Secrets.** ENA submission passes the user's Webin password on curl's and webin-cli's command lines.
The runner logs every command in full (decision 8) and puts it in `ToolError`, which reaches the
`FAILED` marker. `ToolRunner(..., secrets=[...])` shows each secret as `<hidden>` in everything the
runner logs or raises: commands, captured stdout/stderr and errors. The tool still gets the real value.
The command lines themselves are unchanged (the #70 golden records them), so the password stays
visible to `ps` on the machine while a tool runs, as it was before.

**A batch that talks to ENA.** Decisions 1–4 apply, with these specifics:
- **Before the loop:** the submission template and, if asked for, the new project. Without them there's
  nothing to submit to, so a failure stops the action with a dialog (`project_logFile.txt` /
  `project_tools.log` hold the detail) and no sample is submitted.
- **curl exits 0 on an HTTP error** (e.g. a refused login). The receipt is therefore checked: no
  project or sample accession raises `ValueError`. Before, the module crashed on `None`.
- **webin-cli** exits non-zero when validation or submission fails, and the sample fails. Its
  messages go to stdout (`fastqReceipt`), so their tail is added to the marker. Before, the batch
  carried on with blank accessions.
- **Partial submissions aren't rolled back.** ENA has no delete call, and test submissions are
  discarded within 24 hours. A sample that fails after registration keeps its sample accession in
  `accessionNumbersTable.txt`, with no run or experiment, so its reads can be submitted again with
  "New sample" = No.
- A sample missing from the sample table was `exit()`, which closed the app. It is now an ordinary
  sample failure, and so is a sample with no row in the reads table (before: silently skipped).
