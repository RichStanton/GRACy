"""List the parts of a delivered genome that few reads cover (#297).

A **low-coverage stretch** is a part of the delivered genome with fewer than MIN_READS reads. The genome
has ordinary bases there, most of them right, so nothing in it shows which rest on little evidence. Stage 6
calls `check_low_coverage` on the genome it has delivered and `write_files` to put two files beside it: a
list of the stretches and a copy with them as N. The genome itself isn't changed.

How reads are counted: the cleaned assembly reads are aligned to the delivered genome and duplicates left
out. If that leaves anything thin, the fill reads are aligned too, as stage 5 may have closed a gap with
them, and each base gets the higher of its two depths. Not the sum: by default the fill reads are the
assembly reads before deduplication. Reads always run out at a genome's two ends, so a stretch there under
100 bases long (gapreport.edge_taper) isn't listed.
"""

import collections
import os
import shutil

import gapreport
from alignment import align_pe, bowtie2_index
from genomeends import read_fasta
from toolrunner import ToolError

MIN_READS = 10
WORK_FOLDER = "lowCoverage"   # in the folder it is called from; removed when the check ends
NOT_CHECKED = "low coverage not checked"

# stretches: (start, end, lowest depth) each, 0-based with the end not included, as BED has them;
# length: the genome's; failure: why the check couldn't run, or None.
LowCoverage = collections.namedtuple("LowCoverage", "stretches length failure")


def thin_stretches(depths):
    """The stretches of `depths` (reads at each base of a genome) under MIN_READS."""
    stretches, start = [], None
    for at, reads in enumerate(depths + [MIN_READS]):   # the last one closes a stretch at the end
        if reads < MIN_READS:
            if start is None:
                start, lowest = at, reads
            lowest = min(lowest, reads)
        elif start is not None:
            if not gapreport.edge_taper(start + 1, at, len(depths)):
                stretches.append((start, at, lowest))
            start = None
    return stretches


def higher(one, other):
    """At each base, the higher of two depths."""
    return [max(pair) for pair in zip(one, other)]


def _depths(index, name, read1, read2, length, threads, runner):
    """How many of the reads, duplicates left out, cover each base of the genome in `index`."""
    prefix = os.path.join(WORK_FOLDER, name)
    aligned = align_pe(runner, index, read1, read2, prefix, threads=threads)
    grouped, deduplicated, table = prefix + "_grouped.bam", prefix + "_deduplicated.bam", prefix + "_depth.txt"
    runner.run("picard", "AddOrReplaceReadGroups", "I=" + aligned, "O=" + grouped, "SO=coordinate", "RGID=id",
               "RGLB=library", "RGPL=Ilumina", "RGPU=machine", "RGSM=Consensus", "VALIDATION_STRINGENCY=SILENT")
    runner.run("picard", "MarkDuplicates", "I=" + grouped, "O=" + deduplicated, "VALIDATION_STRINGENCY=SILENT",
               "M=" + prefix + ".metrics")
    runner.run("samtools", "depth", "-aa", deduplicated, stdout=table)   # -aa: a line for every base
    with open(table) as fh:
        depths = [int(line.rstrip("\n").split("\t")[2]) for line in fh]
    if len(depths) != length:
        raise ValueError("samtools depth gave %d bases for a genome of %d" % (len(depths), length))
    return depths


def check_low_coverage(genome_path, assembly_reads, fill_reads, threads, runner):
    """Find the low-coverage stretches of the genome in `genome_path`; returns LowCoverage. Each reads
    argument is a (read 1, read 2) pair of paths; `fill_reads` may be None. Works in WORK_FOLDER.

    Best effort: the genome is already delivered, so a check that can't run says why in `failure`
    instead of raising.
    """
    try:
        shutil.rmtree(WORK_FOLDER, ignore_errors=True)   # an earlier run's, if it was stopped
        os.makedirs(WORK_FOLDER)
        length = len(read_fasta(genome_path))
        if not length:
            raise ValueError("the genome is empty")
        genome, index = os.path.join(WORK_FOLDER, "genome.fasta"), os.path.join(WORK_FOLDER, "genome")
        shutil.copy(genome_path, genome)   # the tools can't take every batch folder's path
        bowtie2_index(runner, runner.installation_directory, genome, index, quiet=True)
        depths = _depths(index, "assembly", *assembly_reads, length, threads, runner)
        stretches = thin_stretches(depths)
        if stretches and fill_reads is not None:
            stretches = thin_stretches(higher(depths, _depths(index, "fill", *fill_reads, length, threads, runner)))
        return LowCoverage(stretches, length, None)
    except ToolError as exc:
        reason = ("%s exited %s" % (exc.tool, exc.returncode) if exc.returncode is not None
                  else "%s not installed" % exc.tool)
    except (OSError, ValueError, IndexError) as exc:
        reason = "%s: %s" % (type(exc).__name__, exc)
    finally:
        shutil.rmtree(WORK_FOLDER, ignore_errors=True)
    return LowCoverage([], None, reason)


def output_paths(genome_path):
    """The two files beside a delivered <name>_genome.fasta: the list and the masked copy."""
    folder, name = os.path.split(genome_path)
    sample = name[:-len("_genome.fasta")]
    return (os.path.join(folder, sample + "_lowCoverage.bed"), os.path.join(folder, sample + "_genome_masked.fasta"))


def remove_files(genome_path):
    """Remove an earlier run's two files: they are about the genome being replaced."""
    for path in output_paths(genome_path):
        if os.path.lexists(path):
            os.remove(path)


def write_files(genome_path, stretches):
    """Write the list (BED: name, start, end, lowest depth) and the masked copy; both even if nothing is thin."""
    with open(genome_path) as fh:
        name = fh.readline()[1:].split()[0]
    bases = read_fasta(genome_path)
    bed, masked_copy = output_paths(genome_path)
    with open(bed, "w") as fh:
        for start, end, lowest in stretches:
            fh.write("%s\t%d\t%d\t%d\n" % (name, start, end, lowest))
            bases = bases[:start] + "N" * (end - start) + bases[end:]
    with open(masked_copy, "w") as fh:
        fh.write(">%s_masked\n" % name)
        fh.writelines(bases[at:at + 60] + "\n" for at in range(0, len(bases), 60))


def _amount(found):
    thin = sum(end - start for start, end, _ in found.stretches)
    percent = 100.0 * thin / found.length
    return "%s base%s (%s) covered by fewer than %d reads" % (
        "{:,}".format(thin), "" if thin == 1 else "s", "%.1f%%" % percent if percent >= 0.1 else "under 0.1%", MIN_READS)


def summary_warnings(found):
    """The batch summary's phrase (#123): how much is thin, or that the check couldn't run. [] if nothing is."""
    if found.failure is not None:
        return [NOT_CHECKED]
    return [_amount(found)] if found.stretches else []


def warning_lines(found, genome_name):
    """logFile.log's line for the genome in the file `genome_name`; none if nothing is thin."""
    if found.failure is not None:
        return ["WARNING! The genome was not checked for low coverage: %s\n" % found.failure]
    if not found.stretches:
        return []
    bed, masked_copy = output_paths(genome_name)
    return ["WARNING! %s, in %d stretch%s of %s (listed in %s; N in %s)\n" % (
        _amount(found), len(found.stretches), "" if len(found.stretches) == 1 else "es", genome_name, bed, masked_copy)]
