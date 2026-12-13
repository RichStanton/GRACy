"""Check a sample's input FASTQ pair is structurally sound before any tool reads it.

Issue #86; design in ADR-0006. Every module that processes reads calls check_pair() at the start of
each sample. A damaged file raises FastqError, which fails that sample through the per-sample
failover (ADR-0004) with a message naming the file, the record and what's wrong.
"""

import os

GZIP_MAGIC = b"\x1f\x8b"


class FastqError(ValueError):
    pass


def check_fastq(path):
    """Return the number of records in one FASTQ; raise FastqError on the first problem."""
    name = os.path.basename(path)
    with open(path, "rb") as fh:
        if path.endswith(".gz") or fh.read(2) == GZIP_MAGIC:
            raise FastqError("%s: compressed input is not supported; decompress first" % name)
        fh.seek(0)
        lines = iter(fh)
        n = 0
        for header in lines:
            if header[:1] != b"@":
                if not header.strip() and all(not rest.strip() for rest in lines):
                    break   # only blank lines left: tools accept them, so the check does too
                raise FastqError("%s: record %d does not start with '@'" % (name, n + 1))
            n += 1
            seq = next(lines, None)
            if seq is None:
                raise FastqError("%s: record %d is incomplete (file ends after its header)" % (name, n))
            plus = next(lines, None)
            qual = next(lines, None)
            if qual is None:
                raise FastqError("%s: record %d is incomplete (file ends before its quality line)" % (name, n))
            if plus[:1] != b"+":
                raise FastqError("%s: record %d has no '+' on its third line" % (name, n))
            seq_len = len(seq.rstrip(b"\r\n"))
            qual_len = len(qual.rstrip(b"\r\n"))
            if qual_len != seq_len:
                raise FastqError("%s: record %d has a quality line of length %d but a sequence of length %d"
                                 % (name, n, qual_len, seq_len))
        return n


def check_pair(read1, read2):
    """Return the number of records in the pair; raise FastqError on the first problem."""
    n1 = check_fastq(read1)
    n2 = check_fastq(read2)
    for path, n in ((read1, n1), (read2, n2)):
        if n == 0:
            raise FastqError("%s: holds no reads" % os.path.basename(path))
    if n1 != n2:
        raise FastqError("%s has %d records but %s has %d"
                         % (os.path.basename(read1), n1, os.path.basename(read2), n2))
    return n1
