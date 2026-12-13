"""Remove a completed sample's intermediate files ("Leave intermediate files: No"), #129.

An **intermediate file** is one a pipeline stage writes for its own work, in the sample's stage
folders, that the delivered genome, the reports a user reads and a re-run with stages switched off
don't need. Everything in the six stage folders except KEEP is one. The assembly pipeline calls
`clean_up` once, when a sample completes with the setting at `No` (the default); a failed sample
keeps everything, for diagnosis. Best effort: the genome is already delivered, so a file that can't be
removed is a warning, never a failure. The decisions are on #129.
"""

import os
import shutil

# Links to the conf's reads with plain names, made by every run for the tools (#284).
READ_LINKS = "readLinks"

STAGE_FOLDERS = ("1_cleanReads", "2_spadesAssembly", "3_scaffoldsOrientation", "4_createConsensus",
                 "5_refineAssembly", "6_createConsensus")

# Stage folder -> the files kept there; "{name}" is the sample's Project_name. Files outside the
# stage folders (logFile.log, tools.log, the conf) are never touched.
KEEP = {
    # hand-offs: stages 2-4 and 6 read them on a re-run (createCenterScaffold.py reads the _hq pair)
    "1_cleanReads": ("qualityFiltered_1.fq", "qualityFiltered_2.fq", "{name}_hq_1.fastq", "{name}_hq_2.fastq"),
    "2_spadesAssembly": ("scaffolds.fasta", "assemblyStatistics.txt"),
    "3_scaffoldsOrientation": ("finalScaffold.fasta", "insert_size_histogram.pdf"),
    "4_createConsensus": ("{name}_genome.fasta",),
    "5_refineAssembly": ("finalScaffold.fasta", "notRefined.txt"),   # notRefined: the gaps left open
    # The BAM and VCF are the reads and variants against this folder's <name>_genome.fasta, before
    # the last consensus was applied (picard names the BAM's index dedupped.bai).
    "6_createConsensus": ("{name}_genome.fasta", "output_filtered.vcf.gz", "output_filtered.vcf.gz.tbi",
                          "dedupped.bam", "dedupped.bai"),
}


def remove_intermediates(sample_dir, project_name):
    """Delete everything in `sample_dir`'s six stage folders except KEEP; return (files, bytes)
    removed. A link is removed, never what it points to (stage 1 links the user's reads)."""
    files = size = 0
    for folder in STAGE_FOLDERS:
        path = os.path.join(sample_dir, folder)
        if not os.path.isdir(path):
            continue   # the run started after this stage, or never reached it
        keep = {k.format(name=project_name) for k in KEEP[folder]}
        for entry in os.listdir(path):
            if entry in keep:
                continue
            target = os.path.join(path, entry)
            if os.path.isdir(target) and not os.path.islink(target):
                for dirpath, dirnames, filenames in os.walk(target):
                    for name in filenames + [d for d in dirnames if os.path.islink(os.path.join(dirpath, d))]:
                        files += 1
                        size += os.lstat(os.path.join(dirpath, name)).st_size
                shutil.rmtree(target)
            else:
                files += 1
                size += os.lstat(target).st_size
                os.remove(target)
    return files, size


def remove_read_links(sample_dir):
    """Remove the links in READ_LINKS, never the reads they point to, then the folder, unless someone put
    something else there. Not counted with the files removed: they hold nothing."""
    folder = os.path.join(sample_dir, READ_LINKS)
    if not os.path.isdir(folder):
        return
    for entry in os.listdir(folder):
        if os.path.islink(os.path.join(folder, entry)):
            os.remove(os.path.join(folder, entry))
    if not os.listdir(folder):
        os.rmdir(folder)


def log_line(files, size):
    """The sample log's line saying what was removed (#129)."""
    mb = size / (1024 * 1024)
    amount = ("%.1f" % mb) if mb < 10 else ("%d" % round(mb))
    return "Intermediate files removed: %d file%s, %s MB (Leave intermediate files: No)\n" % (
        files, "" if files == 1 else "s", amount)


NOT_ALL_REMOVED = "intermediate files not all removed"   # the batch summary's warning (#123)


def clean_up(sample_dir, project_name):
    """Remove the sample's intermediate files, best effort; return (text for logFile.log, warnings
    for the batch summary). A file that can't be removed stops the clean-up and gives a warning."""
    try:
        remove_read_links(sample_dir)
        return log_line(*remove_intermediates(sample_dir, project_name)), []
    except OSError as exc:
        return ("WARNING! Intermediate files not all removed (Leave intermediate files: No): %s: %s\n"
                % (type(exc).__name__, exc)), [NOT_ALL_REMOVED]
