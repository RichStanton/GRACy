"""Assembly stage 1: quality-filter a sample's reads with prinseq, then re-pair the mates (#106).

Called in-process with the checked AssemblyConfig (assemblyconf, #15). This replaces
`runQualityFiltering.py`, which read the same six settings back from a `qualityFiltering.conf`
that stage 1 wrote only to pass them between two scripts.
"""


def quality_filter(config, read1, read2, name, runner):
    """Filter `read1`/`read2` into `<name>_hq_1.fastq` / `<name>_hq_2.fastq` in the working folder,
    with prinseq's report for each mate in `<name>_hq_<mate>_filterStats.txt`.

    Raises toolrunner.ToolError if prinseq or the mate merge fails.
    """
    settings = ["-min_qual_mean", config.min_qual_mean]
    # A trim set to `no` in the conf is None here: give prinseq no option for it.
    if config.trim_left is not None:
        settings += ["-trim_left", config.trim_left]
    if config.trim_qual_right is not None:
        settings += ["-trim_qual_right", config.trim_qual_right, "-trim_qual_type", "mean"]
    if config.trim_qual_window is not None:
        settings += ["-trim_qual_window", config.trim_qual_window]
    if config.trim_qual_step is not None:
        settings += ["-trim_qual_step", config.trim_qual_step]
    if config.min_len is not None:
        settings += ["-min_len", config.min_len]

    for mate, reads in (("1", read1), ("2", read2)):
        args = (["-fastq", reads, "-out_format", "3"] + settings
                + ["-out_good", name + "_hq_" + mate, "-out_bad", "badReads" + mate])
        runner.run("prinseq-lite.pl", *args, stdout=name + "_hq_" + mate + "_filterStats.txt")
    runner.run("python3", runner.installation_directory + "src/scripts/assembly/utils/mergeQualFilteredMates.py",
               name + "_hq_1.fastq", name + "_hq_2.fastq")
