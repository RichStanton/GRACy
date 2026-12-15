"""How many usable reads cover each base of the reference, for SNP calling (#338).

**Usable reads** are those lofreq counts: in a proper pair, not duplicates, with the base at the quality
cutoff or above. lofreq reports no SNP where fewer than MIN_READS cover a base (its default filter,
--cov-min 10), so a part of the reference under that is one where no SNP can be found: a **low-coverage
stretch**. `count` counts them in the BAM lofreq called from; `report` turns the depths into the sample log's lines
and its warnings.
"""

import collections
import statistics

MIN_READS = 10
MOST_UNDER = 0.05   # more of the reference than this under MIN_READS: the sample warns

# Which reads lofreq counts, and so `count` too: one definition, so a change to lofreq's (#344) changes both.
# lofreq leaves out reads not in a proper pair unless given --use-orphan, and duplicates always.
PROPER_PAIRS_ONLY = True

# warnings: for the batch summary and the log; log: the lines the sample's log always gets.
Coverage = collections.namedtuple("Coverage", "warnings log")


def lofreq_options(base_quality):
	"""lofreq call's options for the reads and bases it counts."""
	return ["-q", str(base_quality), "-Q", str(base_quality)] + ([] if PROPER_PAIRS_ONLY else ["--use-orphan"])


def count(runner, bam, base_quality, table):
	"""{record: usable reads at each base} of a sorted BAM, every record of its header in full. `table`:
	the path samtools depth writes to. Its default filter leaves out duplicates, secondary alignments and
	reads that failed QC, as lofreq's does."""
	reads = ["samtools", "view", "-u"] + (["-f", "2"] if PROPER_PAIRS_ONLY else []) + [bam]
	runner.run_pipeline(reads, ["samtools", "depth", "-aa", "-q", str(base_quality), "-"], stdout=table)
	depths = {}
	with open(table) as fh:
		for line in fh:
			record, _, reads_here = line.rstrip("\n").split("\t")
			depths.setdefault(record, []).append(int(reads_here))
	return depths


def _percent(share):
	"""A whole percent from 10%, one decimal under it: 37%, 5.1%, 0%."""
	text = "%.0f" % (100 * share) if share >= 0.1 else "%.1f" % (100 * share)
	return (text[:-2] if text.endswith(".0") else text) + "%"


def stretches(profile):
	"""The low-coverage stretches of one record's depths: (start, end), 1-based, both included."""
	found, start = [], None
	for at, reads in enumerate(profile + [MIN_READS], 1):   # the last one closes a stretch at the end
		if reads < MIN_READS and start is None:
			start = at
		elif reads >= MIN_READS and start is not None:
			found.append((start, at - 1))
			start = None
	return found


def _bases(count):
	return "%s base%s" % ("{:,}".format(count), "" if count == 1 else "s")


def report(depths, genes, reference):
	"""The log lines and warnings for `depths`, {record: usable reads at each base}."""
	every = [reads for profile in depths.values() for reads in profile]
	under = sum(1 for reads in every if reads < MIN_READS)
	log = ["median %s usable reads per base; %s of the reference (%s bases) has fewer than %d" % (
		"{:,}".format(int(statistics.median(every))), _percent(under / len(every)), "{:,}".format(under), MIN_READS)]
	for record, profile in depths.items():
		log += ["low-coverage stretch %s:%d-%d, %s" % (record, start, end, _bases(end - start + 1))
		        for start, end in stretches(profile)]
	for gene in genes:
		profile = depths.get(gene.record, next(iter(depths.values())) if len(depths) == 1 else None)
		if profile is None:
			continue
		bases = [at for start, end in gene.exons for at in range(start, end + 1)]
		thin = sum(1 for at in bases if at > len(profile) or profile[at - 1] < MIN_READS)
		if thin:
			log.append("%s: %s of %s bases under %d usable reads" % (
				gene.name, "{:,}".format(thin), "{:,}".format(len(bases)), MIN_READS))
	warnings = []
	if not any(every):   # no SNP can be found anywhere, and not for want of a few reads
		warnings.append("no reads match the reference (%s)" % reference)
	elif under / len(every) > MOST_UNDER:
		warnings.append("low coverage: %s of the reference has fewer than %d usable reads, where no SNP can be found" % (
			_percent(under / len(every)), MIN_READS))
	return Coverage(warnings, log)
