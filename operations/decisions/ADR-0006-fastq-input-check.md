# ADR-0006 — Check every input FASTQ's structure before a sample runs, always

- **Status:** accepted
- **Date:** 2026-12-05
- **Issue:** #86 (decisions recorded on the issue, 2026-12-05)

## Context

[ADR-0004](ADR-0004-command-runner.md) makes a failed tool fail its sample. Its #52 addendum also
reads prinseq's stderr, because prinseq exits 0 on error. One kind of damaged input still gets past
both: a FASTQ cut off **exactly at a line break** (for example, a copy that stopped part-way through).
prinseq-lite 0.20.4 drops the incomplete last record with no `ERROR:` line and exits 0. Assembly
stage 1 then carries on with a damaged file and nothing reports it. In modules where trim_galore or
bowtie2 read the reads first, some of these cases fail already, but with tool-specific messages.

Facts that shaped the decision (measured 2026-12-05, details on #86):
- **Compressed input:** no module that processes reads accepts `.fastq.gz`. Reads filtering,
  genotyping and SNP calling offer only `*.fastq *.fq` in their file pickers. Assembly takes paths
  typed into its `.conf` and has no gzip handling. ENA submission takes only `.fastq.gz`, but it
  uploads them without reading them.
- **Cost:** a stdlib prototype on the bundled Python 3.7 checks about **900 MB/s, linear in size**:
  0.07–0.09 s for `testDataset/` (a 66 MB pair), about 6–9 s for a 5.2 GB pair. prinseq takes 4.5 s
  on the same `testDataset/` pair, so the check adds about 2% to stage 1's first step. On HPC
  shared storage, cold reads will be limited by storage speed instead (about 25 s for 5 GB at
  200 MB/s). Some of that is recovered when the files are still cached for the first tool.

## Decision

Every module that processes reads (**assembly, genotyping, reads filtering, SNP calling**) checks
each sample's input FASTQs at the start of that sample, through one helper,
`src/scripts/utils/fastqcheck.py`. The check is **always on**; there's no setting to turn it off. It
fails the sample, through ADR-0004's per-sample failover, if:
- the file is gzip-compressed (name ends `.gz`, or it starts with the bytes `1f 8b`): "compressed
  input is not supported; decompress first";
- a record is incomplete, doesn't start with `@`, has no `+` on its third line, or has a quality
  line of a different length from its sequence;
- the two mates of a pair have different numbers of records.

The message names the file, the record number and the problem, e.g. "merlin_1.fastq: record 601 is
incomplete (file ends after its header)".

## Why

- **Every module, not assembly stage 1 only:** it's the same small call everywhere, and its message
  is clearer than any tool's. It also doesn't depend on which tool happens to read the file first,
  which can change.
- **Always on, not a setting:** the cost is small next to the tools that run afterwards. A setting
  would mostly be left at its default, and turning it off would bring back the silent-loss case
  this check exists to catch.
- **Reject gzip, don't decompress it:** no module that processes reads supports `.gz` today. Reading
  it in the check alone would pass files that the tools can't use. Rejecting it turns a possible
  silent failure (prinseq given a `.gz` path in an assembly `.conf`) into a clear one. Supporting
  compressed input would be its own issue.
- **Alternatives considered:** a stderr pattern can't see a cut at a line break (ADR-0004 addendum);
  relying on tools' own checks leaves the outcome tool-dependent; counting lines alone (`wc -l`) would
  miss defects inside a record.

## Consequences

- Each read-processing module's per-sample loop calls the check before its first tool. A sample
  with damaged reads fails at the check, with a `FAILED` marker naming it, and the batch continues.
- Assembly's `--with-failing-genome` smoke test now fails its bad sample at the input check, not in
  stage 1 at prinseq's `ERROR:` line. The harness expectation changes in the #86 PR.
  ADR-0004's stderr pattern for prinseq stays as a second line of defence.
- Every input is read once more before processing: about 1 s per GB of input pair on local disk,
  more on network storage.
- Supporting `.fastq.gz` input later means changing this check and every tool's input handling
  together.

## Addendum — 2026-12-05: blank lines at the end of a file are ignored

Tools accept a FASTQ that ends with blank lines (an extra newline is a common leftover of copying or
editing), so the check ignores blank lines **at the very end** of a file. A blank line anywhere else
still fails the sample ("record N does not start with '@'"). Decided by the maintainer during #86.
