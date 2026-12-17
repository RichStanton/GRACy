# Delivery method

How change is delivered for GRACy. `CLAUDE.md` summarises this in a few lines; the detail lives here.

## The unit of work

- **Work = a GitHub issue** on `RichStanton/GRACy-NG` (this fork — see `docs/agents/issue-tracker.md`).
  Always scope `gh` with `--repo RichStanton/GRACy-NG` (this clone also has an `upstream` remote).
- **One issue → one PR.** Claude builds and verifies on a branch; **you own decisions, forks, and
  merges.** Only housekeeping (repo consolidation, docs) goes straight to `master`.
- **Triage labels:** `needs-triage` · `needs-info` · `ready-for-agent` · `ready-for-human` · `wontfix`
  (see `docs/agents/triage-labels.md`).

## The pipeline

Each stage is a skill; run them in order. Earlier stages can be skipped when the work is already
well-specified (e.g. a confirmed bug can go straight to `tdd`).

1. **`grill-me` / `grill-with-docs`** — align on what and why.
2. **`to-prd`** — turn the aligned idea into a spec issue.
3. **`to-issues`** — break the spec into independently-grabbable, vertical-slice issues.
4. **`triage`** — gate each issue to `ready-for-agent` (fully specified, AFK-ready) or `ready-for-human`.
5. **`tdd` / `diagnose`** — execution. `diagnose` to investigate; **`tdd` to build or fix.**

## Execution is test-first (`/tdd`)

Changes are delivered **red → green → refactor — not fix-first-test-after**:

1. **Plan** — agree the behaviour(s) to test with the maintainer *before* writing code.
2. **RED** — write ONE failing test that captures the behaviour (or reproduces the bug).
3. **GREEN** — minimal code to make it pass.
4. **Refactor** — only once green; re-run tests after each step.

Rules from the `tdd` skill: one test → one change at a time; test **behaviour through public
interfaces**, not implementation details; **never write all tests up front**; every change **ships
with its committed test**.

Tests live in `tests/` (stdlib `unittest`, no extra deps):

```bash
src/condaApp/bin/python -m unittest discover -s tests -v
```

**CI** (`.github/workflows/tests.yml`, #238) runs this suite on every push to `master` and every PR,
on GRACy's real envs: it runs `install.sh` (then again, which must find every env up to date) and the
suite on `src/condaApp` with Qt offscreen, through `tests/ci_run.py`, which **fails on any skip not in
its allow-list** (in CI every env is installed, so a skip is a test that didn't run). It is a required
status check on `master`.

The pipeline-level end-to-end **smoke tests** (#11) are the safety net for the structural changes,
checked against the goldens. CI runs them too (`.github/workflows/smoke.yml`, one parallel job per
golden): on demand (Actions → smoke → Run workflow), on a PR that changes `envs/*.lock`, and on a PR
labelled **`smoke`**. They aren't a required check, but **a PR that changes `envs/*.lock` or a
pipeline links a green smoke run in its description** (label it `smoke` to get one). A golden a runner
doesn't reproduce is investigated, never re-recorded just to make CI green. By hand:

```bash
bash tests/harness/smoke_assembly.sh --golden tests/expected/smoke_assembly.fingerprint
bash tests/harness/smoke_assembly.sh --variant-reads --golden tests/expected/smoke_assembly_var.fingerprint
bash tests/harness/smoke_assembly.sh --coverage-gap --golden tests/expected/smoke_assembly_gap.fingerprint
bash tests/harness/smoke_assembly.sh --missing-end --golden tests/expected/smoke_assembly_missing_end.fingerprint
```

The second (merlinVar: Merlin + 4,000 SNPs) is the only run that exercises variant calling and
consensus; run both for any change to the assembly pipeline. The third (#58: two deliberate gaps, one
closed, one left open) is the only run that exercises stage 5's gap closing; it is **required for any
change to stage 5, `maskLowCoverage.py`, the join helpers or what they call**. The fourth (#116: a
missing 5' end) is the only run that exercises the missing-end report; it is **required for any change
to stage 6's end handling (`completeGenome2.py`) or `genomeends.py`**. Each run takes ~4 GB, so run
them one at a time.

Other modules have their own smoke tests as they're added (#66–#70); run a module's smoke test for
any change to that module, e.g. annotation:
`bash tests/harness/smoke_annotation.sh --golden tests/expected/smoke_annotation.manifest`,
or SNP calling: `bash tests/harness/smoke_snpcalling.sh --golden tests/expected/smoke_snpcalling.manifest`
(and with Deduplication = No: `--no-dedup --golden tests/expected/smoke_snpcalling_nodedup.manifest`),
or reads filtering: `bash tests/harness/smoke_readsfiltering.sh --golden tests/expected/smoke_readsfiltering.manifest`,
or genotyping (memory-heavy: run alone): `bash tests/harness/smoke_genotyping.sh --golden tests/expected/smoke_genotyping.manifest`
(and its likely-mixed check: `--mixed-sample`, no golden),
or ENA submission (no network, never contacts ENA): `bash tests/harness/smoke_dbsubmission.sh --golden tests/expected/smoke_dbsubmission.manifest`.

## The manual is updated in the same PR

The user manual (`docs/manual/`, [ADR-0009](../decisions/ADR-0009-markdown-user-manual.md)) describes
GRACy as it is. **A PR that changes something a user would notice updates the chapter that describes
it, in the same PR**, as part of "done": a window, a setting, an output file or what's in it, a
warning's or error's wording, an install step. If a window changed, re-run
`src/condaApp/bin/python docs/manual/screenshots.py` (the launcher's image needs Xvfb) and commit the images.
Until a module's chapter is written (it says "Still to be written" and links its issue), note the
change on that chapter's issue instead. No test can tell whether a change is user-visible, so review
checks this; the manual's CI job (`.github/workflows/manual.yml`) checks that the PDF still builds.

## Autonomous (AFK) execution

When Claude works unattended, autonomy is bounded by the triage-label gate:

- **Scope ceiling = the `ready-for-human` gate.** `ready-for-agent` issues are fair game AFK;
  `ready-for-human` items (the structural work, #12+) are **never started** without the maintainer,
  even when they sit next in the dependency order.
- **Confirm the ceiling before a batch** — agree which issues are in scope up front.
- **Packaging:** each **bug fix is its own PR** (it ships with its committed test); pure
  **housekeeping issues are grouped** into one or two PRs to keep review load down.
- **No self-merge.** Claude opens PRs and leaves them open; **the maintainer reviews and merges.**
  A one-off "merge this" is a per-PR authorisation, not standing permission.
- **Judgement calls go in the PR body.** If a fix turns out deeper than the issue described, or a
  changed variable is dead/unused, say so in the PR so the reviewer can weigh it.

## Tooling

- **`gh` is authenticated as `RichStanton`** via `~/.config/gh/hosts.yml` (token scopes `repo`,
  `workflow`, `read:org`, `gist`). `workflow` is needed to push changes under `.github/workflows/`.
  Always pass `-R RichStanton/GRACy-NG`, because default-repo resolution is ambiguous with `upstream` present.
- **Pushes go through Claude's Linux `git`**, which gets its credentials from `gh`
  (`credential.https://github.com.helper = !/usr/bin/gh auth git-credential` in `~/.gitconfig`). No
  token is stored in `~/.git-credentials`. (Before 2026-11-28 pushes used a stored PAT for another
  account; that token has been revoked.) The user's interactive terminal `git` may sign in as a
  different account; if a push from there gets a 403, push from Claude's side.
- **Run tests with the bundled interpreter**, headless: `QT_QPA_PLATFORM=offscreen
  src/condaApp/bin/python -m unittest discover -s tests`.

## Other rules

- **Decisions that gate work or would surprise a future reader → an ADR** in `operations/decisions/`.
- **Backlog:** the work items are GitHub issues; [`backlog.md`](./backlog.md) is the git-tracked
  index, with each item's state.
