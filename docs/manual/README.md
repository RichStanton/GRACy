# GRACy-NG user manual

**GRACy-NG — Genome Reconstruction and Annotation of Cytomegalovirus.** This manual describes GRACy-NG,
a fork of GRACy, as it is now. If you know upstream GRACy or its 2020 manual, [chapter
12](12-differences-from-upstream.md) lists what is different.

## Chapters

1. [What GRACy is](01-what-gracy-is.md)
2. [Installing](02-installing.md)
3. [Launching and the GUI](03-launching-and-the-gui.md)
4. [Reads filtering](04-reads-filtering.md)
5. [Genotyping](05-genotyping.md)
6. [De novo assembly](06-de-novo-assembly.md)
7. [Annotation](07-annotation.md)
8. [SNP calling](08-snp-calling.md)
9. [ENA submission](09-ena-submission.md)
10. [Troubleshooting and known limitations](10-troubleshooting.md)
11. [Running the whole pipeline](11-running-the-whole-pipeline.md)
12. [Differences from upstream GRACy](12-differences-from-upstream.md)

## The PDF

`bash docs/manual/build.sh` builds the manual as one PDF (`docs/manual/_build/GRACy-manual.pdf`). The
first run creates the docs env it needs (pandoc and typst) from `envs/docs.lock`. CI builds the PDF on
every pull request that changes the manual and keeps it as an artifact.

## Screenshots

The images in `img/` come from `screenshots.py`, which opens GRACy's windows without a display:
`src/condaApp/bin/python docs/manual/screenshots.py`. Re-run it when a window changes, rather than
taking screenshots by hand. The launcher's image needs Xvfb (`sudo apt install xvfb`) and is left as it
is without it. Chapter 3's batch images and the plots in chapters 4 and 5 come from real runs of about two
minutes in all; `--quick` leaves them out.

## Keeping it current

A change a user would notice updates its chapter in the same pull request
([ADR-0009](../../operations/decisions/ADR-0009-markdown-user-manual.md)).
