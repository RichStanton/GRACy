# ADR-0013 — The fork is GRACy-NG, versioned from 1.0.0

- **Status:** accepted
- **Date:** 2026-12-17 (#394)

## Context

This fork had no name or version of its own. It was called GRACy, like upstream, and it carries upstream's
tags: v0.1 to v0.7 (2020) and v0.4.5 (January 2026), the last of them 542 commits before this fork's master.
`pyproject.toml` said `0.1.0`, which nothing read. The run record names the commit (#236, ADR-0011), so a
run can be traced, but a user couldn't say which GRACy they had or cite a version of it. #380 and #388 made
the fork citable, still under upstream's name.

## Decision

- **The fork is GRACy-NG** ("new generation"): the README, the manual, `CITATION.cff`, `pyproject.toml` and the
  launcher's window say so. Running text may still say GRACy for the program.
- **Its versions are semantic and start at 1.0.0.** The version is written in `pyproject.toml` and
  `CITATION.cff` only (a test keeps them the same); the manual's title page reads it from `pyproject.toml`.
  A release is tagged `v<version>` and titled "GRACy-NG <version>".
- **Files keep their names:** `GRACy.py`, `src/` and its env paths, the scripts and the tests.

## Why

- **A name of its own** tells users and readers of a paper which GRACy was used, without a repository URL.
  It keeps upstream's name in it, because the fork is upstream's program and its paper is the one to cite.
- **1.0.0, not upstream's next number (0.8):** the fork's results differ from upstream's in ways a user must
  know (manual chapter 12), and its next version shouldn't look like a small step from v0.7. Not a calendar
  version (2026.12): that was considered; a semantic version says whether a release changes results or only
  fixes, which matters more to users than the date.
- **Why files keep their names:** renaming `GRACy.py` or the install folder would change every user's launch
  and install commands, and the conda envs record their own path, so a moved install breaks.

## Consequences

- Renaming the GitHub repository to GRACy-NG, updating the links to it and tagging `v1.0.0` follow this
  decision, on the maintainer's go-ahead. GitHub redirects the old URL meanwhile.
- The fork carries upstream's tags. If upstream ever tags its own v1.x, the two will clash in a clone that
  fetches both; the release titles say GRACy-NG.
- A release changes `pyproject.toml` and `CITATION.cff`, then tags.
