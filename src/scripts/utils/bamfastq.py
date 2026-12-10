"""A BAM's read pairs as two FASTQ files, with samtools (#200: replaced bam2fastq 1.1.0).

    bam_to_fastq(runner, "all.bam", "reads")                       # reads_1.fastq, reads_2.fastq
    bam_to_fastq(runner, "dedupped.bam", "dedupped", which="aligned")

Writes what bam2fastq wrote at GRACy's three sites: only complete pairs, named `<name>/1` and
`<name>/2`, reverse-strand reads turned back to the strand they were sequenced on, QC-failed reads
kept, and the filter taken per read, so a pair with one mate aligned is in neither the aligned nor
the unaligned reads. Secondary and supplementary records are left out (bam2fastq paired a
secondary with its primary).
"""

import os

# samtools fastq's -F (records excluded) and -f (records required) for each filter. 0x900:
# secondary and supplementary; 0x4: unaligned.
_FLAGS = {
    "all": ("0x900", "0"),
    "aligned": ("0x904", "0"),
    "unaligned": ("0x900", "0x4"),
}


def bam_to_fastq(runner, bam, prefix, which="all"):
    """Write `bam`'s complete pairs to `<prefix>_1.fastq` and `<prefix>_2.fastq`. `which`: "all",
    "aligned" (both mates aligned) or "unaligned" (neither aligned)."""
    if which not in _FLAGS:
        raise ValueError("bam_to_fastq: which must be one of %s, not %r" % (", ".join(_FLAGS), which))
    exclude, require = _FLAGS[which]
    collated = prefix + "_collated.bam"
    try:
        # Mates next to each other (collate's fast mode, primary records only), as fastq pairs them.
        runner.run("samtools", "collate", "-f", "-r", "100000", "-o", collated, bam)
        # -N: /1 and /2 on every name; singletons and other reads go nowhere, so only pairs are kept.
        runner.run("samtools", "fastq", "-N", "-F", exclude, "-f", require,
                   "-s", os.devnull, "-0", os.devnull,
                   "-1", prefix + "_1.fastq", "-2", prefix + "_2.fastq", collated)
    finally:
        if os.path.exists(collated):
            os.remove(collated)
