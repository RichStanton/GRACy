"""The paired-end alignment chain shared by five sites (#13). Python 3.7.

bowtie2 -> `samtools view -bS -h` -> `samtools sort`, writing <prefix>.sam, <prefix>.bam and
<prefix>_sorted.bam, all through the command runner, so a failing step raises ToolError. Used by
assembly (bowtiePE), SNP calling, reads filtering (Merlin statistics), genotyping and
assembly/utils/gapPrediction.py. Sites whose chain deliberately differs keep their own calls.

Each site passes what it always passed (flags, threads or none, file names), so the commands are
the ones it ran before; only bowtie2's option order is now fixed (see align_pe).
"""


# bowtie2 options for an alignment whose pairs feed a pileup (#321, ADR-0012): mpileup leaves out pairs
# bowtie2 calls improper, and by default bowtie2 calls pairs over 500 bases apart improper, and pairs whose
# reads run past each other (short fragments after trimming). In some clinical samples that left out most
# pairs. With these, 99-100% of mapped pairs count.
PILEUP_PAIRS = ("-X", "1000", "--dovetail")


def bowtie2_index(runner, installation_directory, fasta, name, quiet=False):
    """`bowtie2-build [-q] fasta name` (a Python wrapper, run by its env's python: toolrunner.TOOLS).

    -q goes before the positionals: the wrapper sizes the index from the second-to-last argument (#195).
    """
    runner.run("bowtie2-build", *(["-q"] if quiet else []), fasta, name)


def align_pe(runner, index, read1, read2, prefix, threads=None, bowtie2_args=(), view_args=(), progress=None):
    """Align a read pair to a bowtie2 index; return the sorted BAM's path (<prefix>_sorted.bam).

    bowtie2 [bowtie2_args] -1 read1 -2 read2 -x index -S <prefix>.sam [-p threads]
    samtools view -bS -h [view_args] <prefix>.sam > <prefix>.bam
    samtools sort -o <prefix>_sorted.bam <prefix>.bam

    `threads`: None passes no -p (bowtie2's default, one thread). `progress(step)`, if given, is
    called with "view" and "sort" before those steps and "done" after the last, so a site can keep
    its own progress messages. The SAM and unsorted BAM are left in place (sites read them).
    """
    sam, bam, sorted_bam = prefix + ".sam", prefix + ".bam", prefix + "_sorted.bam"
    report = progress or (lambda step: None)
    runner.run("bowtie2", *bowtie2_args, "-1", read1, "-2", read2, "-x", index, "-S", sam,
               *(["-p", threads] if threads is not None else []))
    report("view")
    runner.run("samtools", "view", "-bS", "-h", *view_args, sam, stdout=bam)
    report("sort")
    runner.run("samtools", "sort", "-o", sorted_bam, bam)
    report("done")
    return sorted_bam
