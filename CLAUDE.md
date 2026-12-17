# CLAUDE.md

Operating guide for Claude Code in this repo. High-signal — it loads every session. It says **how we
work** and **where things live**; depth lives in `operations/` (don't restate it here).

> **Start here each session:** read the newest entry in `operations/journal/` (its `Next session`
> section) and `operations/delivery/backlog.md` — that's what's in flight and where to pick up.

## What this is

**GRACy** (Genome Reconstruction and Annotation of Cytomegalovirus) — a desktop bioinformatics
pipeline app for end-to-end HCMV genome analysis. Wraps ~25 CLI bioinformatics tools in a
Tkinter/PyQt5 GUI, targeting Linux HPC environments and wet-lab scientists. This fork is **GRACy-NG**, versioned
from 1.0.0 in `pyproject.toml` (ADR-0013). This clone is a fork of
[salvocamiolo/GRACy](https://github.com/salvocamiolo/GRACy) (`upstream` remote) with bugfixes/updates;
`origin` is `RichStanton/GRACy-NG`, where issues and PRs for this fork live.

## Where things live (the map)

`operations/` holds durable knowledge — read from it and write to it. Start at `operations/README.md`.

| Path | What it is |
|---|---|
| `operations/architecture/ARCHITECTURE.md` | Current understanding of the codebase, pipeline stages, tool deps. |
| `operations/delivery/README.md` | **The delivery process in full** — pipeline, labels, test-first execution, PR/merge. |
| `operations/delivery/backlog.md` | Git-tracked index of the work items (GitHub issues), with their state. |
| `operations/journal/` | Dated progress log — read the latest to see where things stand. |
| `operations/decisions/` | ADRs, append-only. |
| `operations/archive/` | Historical notes, not maintained (original code review). |
| `src/` | Application code — Tkinter launcher, PyQt5 module GUIs, per-stage scripts. |
| `tests/` | Regression tests (stdlib `unittest`) + `harness/` scripts, `expected/` golden outputs. Run: `src/condaApp/bin/python -m unittest discover -s tests`. Layout + conventions: [`tests/README.md`](tests/README.md). |
| `.claude/agents/` | Project subagents. `tester` — verification specialist (reproduce real failures, red→green, writes only under `tests/`). |
| `docs/manual/` | The user manual: a Markdown file per chapter, `build.sh` (PDF), `screenshots.py` (ADR-0009). |
| `data/` | Reference genome, example configs. |
| `docs/agents/` | Agent-skill docs managed by `setup-matt-pocock-skills` — leave in place. |

## How we work

- **Work = a GitHub issue** on `RichStanton/GRACy-NG`, taken **one issue → one PR**. Claude builds and
  verifies on a branch; **you own decisions and merges**.
- **Execution is test-first (`/tdd`), not fix-first.** The full pipeline and the red→green loop live in
  **[`operations/delivery/README.md`](operations/delivery/README.md)** — read it before executing.
- **A change a user would notice updates the manual (`docs/manual/`) in the same PR** (ADR-0009;
  until a chapter is written, note the change on its issue). Details in the delivery README.
- **Decisions that gate work or would surprise a future reader → an ADR** in `operations/decisions/`.
- **One fact, one home — link, don't restate.** This file is the map; depth lives in `operations/`.

## Local dev

`install.sh` prepends a shebang to `GRACy.py` pointing at `./src/condaApp/bin/python`, installs
**Miniforge** under `src/miniforge` (conda-forge and bioconda only), and creates each env from its
explicit lock in `envs/` (ADR-0008): `src/condaApp` (GRACy's own Python 3.12, PyQt5 5.15),
`src/condaCurrent` (each tool once its upgrade passed #61's bar: samtools 1.25, bwa, bowtie2, picard, varscan,
java, tabix/bgzip, bcftools, exonerate, cd-hit, cap3, lastz, blast, perl, curl and the reads tools), `src/condaTools`
(bedtools 2.29.2 only, held: #199), `src/condaSpades` (ADR-0002), `src/condaLofreq` (lofreq 2.1.5 on htslib 1.24, #198) and
`src/condaLegacy` (ragout, mummer; ADR-0005). Edit an env in `envs/<env>.yml`, then
regenerate its lock with `envs/lock.sh` (`--add`/`--remove` change one package); re-running
`install.sh` brings existing envs to a changed lock. An old `src/conda` (Miniconda, before #193) is unused. Tools are run through the command
runner (`src/scripts/utils/toolrunner.py`, ADR-0004) in migrated code, which is all of assembly,
genotyping, annotation, reads filtering, SNP calling and ENA submission; the launcher starts modules without a shell too (#16), so no `os.system()` is left. Linux/HPC only — no Windows/macOS support despite partial
`sys.platform` checks. Run `bash install.sh` from the repo root; re-running is safe and adds any
missing env. `testDataset/` has sample reads for smoke runs (`tests/README.md`).

## Agent skills

### Issue tracker

GitHub Issues on `RichStanton/GRACy-NG` (this fork). See `docs/agents/issue-tracker.md`.

### Triage labels

Canonical 5-state vocabulary, mapped 1:1 to labels on this repo. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context — architecture/decisions live under `operations/`, not `docs/adr/`/`CONTEXT.md`. See
`docs/agents/domain.md`.
