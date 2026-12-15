# ADR-0009 — A Markdown user manual, built to PDF, kept current in the PR that changes behaviour

- **Status:** accepted
- **Date:** 2026-12-11
- **Issue:** [#118](https://github.com/RichStanton/GRACy/issues/118) (tracking; grilled 2026-12-06 and 2026-12-11)

## Context

The only user manual is `GRACy manual.pdf` at the repo root, upstream's v0.1 manual from 2020. Since
then, about 90 PRs in this fork have changed something a user would notice: Miniforge and six envs,
key-based assembly confs, gap and missing-end reports, input checks, windows that stay responsive
during a run, scratch and output folders, genotyping's mixed-infection flag and k-mer threshold,
annotation's warnings and more. None of them touched the PDF. It also can't be edited, its
screenshots are of upstream's desktop, and its ENA chapter stops mid-sentence.

The wet-lab scientists GRACy is for need a manual that matches the fork as it is now, and that stays
that way.

## Decision

1. **Scope:** this fork only, not offered upstream. The chapters describe the fork as it is. One
   chapter lists the differences from upstream GRACy. The manual uses the name **GRACy — Genome
   Reconstruction and Annotation of Cytomegalovirus** and has an Origins note crediting Salvo
   Camiolo's GRACy and linking to upstream.
2. **Source:** Markdown in `docs/manual/`, one file per chapter, images in `docs/manual/img/`.
   The manual uses the glossary's terms (`operations/architecture/ARCHITECTURE.md`: Sample, Batch,
   Gap, Missing end, Warning, ID card and so on).
3. **PDF:** built, never hand-maintained or committed. It comes from `docs/manual/build.sh`, which runs
   pandoc with **typst** as the PDF engine, from a docs env (`envs/condaDocs.yml` plus its lock, both from
   conda-forge). `install.sh` doesn't install the docs env. CI builds the PDF on every PR that
   touches `docs/manual/`, so a broken build fails, and keeps it as an artifact.
4. **Screenshots** come from a script, `docs/manual/screenshots.py`, run in the app env. It opens
   each window with Qt's offscreen platform, fills it in as its chapter's walkthrough does, runs
   the batch on `testDataset/` where the chapter needs a finished run, and saves the images to
   `docs/manual/img/`. They can be redone with one command.
5. **Each module chapter is verified by a real run** on `testDataset/`, not by reading the code.
6. **The manual stays current in the same PR.** From the moment the skeleton is merged, a PR that
   changes something a user would notice (a window, a setting, an output file, a warning's wording,
   an install step) updates the chapter that describes it, and re-runs `screenshots.py` if a window
   changed. This is part of "done" in `operations/delivery/README.md` and is stated in `CLAUDE.md`.
   Until a module's chapter exists, such a PR notes its change on that chapter's issue. Review checks
   it; no test does.
7. **Manual and architecture:** the manual explains the method at the level a scientist needs to trust
   and interpret the results. `ARCHITECTURE.md` stays the code-level description. The manual links to
   it rather than repeating it.
8. **The README** becomes a quick start that links to the manual. Its detailed content (the assembly
   conf reference) moves into the manual.
9. **The 2020 PDF** moves to `operations/archive/` as upstream's v0.1 manual.
10. **Chapters:**
    1. What GRACy is: purpose, modules, how they fit together, Origins
    2. Installing
    3. Launching and the GUI
    4. Reads filtering
    5. Genotyping
    6. De novo assembly, with `make_confs.py` and the conf reference
    7. Annotation
    8. SNP calling
    9. ENA submission
    10. Troubleshooting and known limitations
    11. Running the whole pipeline (the one-command run, #234 and #236)
    12. Differences from upstream GRACy

    Chapters 4–9 each follow one pattern: what it does, how it works, a walkthrough on
    `testDataset/`, inputs and settings, outputs and how to read them.

## Why

- **Markdown in the repo, not a PDF or a wiki:** the same PR that changes behaviour can change the
  text, reviewers see both in one diff, and GitHub renders it with no build.
- **pandoc with typst, not LaTeX:** pandoc's default PDF route needs a TeX install of several GB.
  typst is one small binary on conda-forge. The PDF is still worth having: wet-lab users print
  manuals.
- **A separate docs env left out of `install.sh`:** users read the manual. Only the people who build
  the PDF need pandoc. Keeping it out keeps the install the size it is.
- **No committed PDF:** a committed build goes stale the way the 2020 PDF did. CI's build is the
  copy to hand out.
- **Scripted offscreen screenshots, not taken by hand:** they can be redone when a window
  changes, and an agent can make them, so the chapters can be built by an agent and reviewed by a
  person. The cost: the images use Qt's default style and fonts, not a desktop theme. They are plain
  but consistent.
- **Same-PR updates:** the 2020 PDF fell behind because nothing tied a change to its documentation.
  No test can tell whether a change is user-visible, so the rule is enforced in review, as the
  golden re-record proof already is.
- **Starting before #234, #236 and #215 are done:** #234 only adds chapter 11, so that chapter
  waits for it and #236 and nothing else does. #215 would at most change a few lines of chapter 4,
  which its PR updates under rule 6.

## Consequences

- #118 is split into chapter issues: a skeleton issue first (directory, chapter stubs, the docs env,
  `build.sh`, CI, `screenshots.py`, the PDF moved, rule 6 written into the delivery README and
  `CLAUDE.md`), then chapters 1–3 with the README move, one issue per module chapter, then
  troubleshooting, the pipeline chapter (blocked by #234 and #236) and the differences chapter.
- The "known drift" list kept on #118 is retired. The chapters are written against the fork as it
  is, so the list isn't needed.
- Every PR after the skeleton carries a manual check in review.
- A window change means re-running `screenshots.py`, so the script has to keep working as the
  windows change.

## Addendum 2026-12-11 (#266)

- **The docs env's file** follows the other envs' naming: `envs/docs.yml` and `envs/docs.lock`, created
  as `src/condaDocs` by `build.sh` the first time it runs (decision 3 said `envs/condaDocs.yml`). A
  change to `envs/docs.lock` doesn't start the pipeline smoke tests.
- **The launcher can't be captured offscreen** (decision 4): it is Tkinter, and Qt's offscreen platform
  only captures Qt windows. The screenshot script's first capture is the reads filtering window
  instead; how the launcher's image is made is settled in #267.

## Addendum 2026-12-12 (#267)

- **The launcher's image** is a grab of the real launcher: `screenshots.py` runs it on a private Xvfb the
  size of its window and grabs that with Pillow. Without Xvfb (`apt install xvfb`) the image is left as it
  is, with a message. Drawing it from `launcher.layout()` was rejected: it could drift from the real
  window. CI installs Xvfb for the test of this capture.

## Addendum 2026-12-15 (#370)

- **Chapters may share a heading's name**, as decision 10's pattern needs (every module chapter has
  *What it does*, *Walkthrough*, *Outputs*…). The PDF build reads each chapter on its own, with pandoc's
  `--file-scope`, so each heading's id starts with its chapter's file name and a link goes to its own
  chapter's heading. Before, the chapters were read as one document, pandoc numbered repeated ids
  (`warnings-1`) and 22 links went to an earlier chapter's heading. Rejected: explicit `{#…}` ids (GitHub
  shows them as text, and each new chapter has to remember them) and renaming the headings.
- **`pdf-links.lua` only** points a link to a whole chapter at its title, and one to another repo file at
  GitHub. A test runs the real `build.sh` on two chapters that share a heading (`MANUAL_TYP` keeps the
  typst it makes); it needs the docs env, so it runs in `manual.yml`.
