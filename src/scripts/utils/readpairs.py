"""Read pair names shared by the modules that take paired FASTQ files (#133, #134, #135; gzipped, #137),
and pairing the files a user chose by name (#145). Stdlib only."""


def get_prefix(a, gz=False):
	"""The sample prefix of a read 1 file name: `s1_1.fastq`, `s1_R1_001.fastq`, `s1_1.fq` or
	`s1_R1_001.fq` (any folder) give `s1`. Decides the output names. None for any other name.
	With gz=True, the gzipped names instead (`s1_1.fastq.gz`, …), as ENA submission takes (#137)."""
	if gz:
		return _get_prefix_gz(a)
	if "_1.fastq" in a:
		return ((a.replace("_1.fastq","").split("/")[-1]))
	if "R1_001.fastq" in a:
		return ((a.replace("_R1_001.fastq","").split("/"))[-1])
	if "_1.fq" in a:
		return ((a.replace("_1.fq","").split("/"))[-1])
	if "R1_001.fq" in a:
		return ((a.replace("_R1_001.fq","").split("/"))[-1])


def _get_prefix_gz(a):
	# ENA submission's getPrefix, moved from its window unchanged (#137).
	if "_1.fastq.gz" in a:
		return ((a.replace("_1.fastq.gz","").split("/")[-1]))
	if "R1_001.fastq.gz" in a:
		return ((a.replace("_R1_001.fastq.gz","").split("/"))[-1])
	if "_1.fq.gz" in a:
		return ((a.replace("_1.fq.gz","").split("/"))[-1])
	if "R1_001.fq.gz" in a:
		return ((a.replace("_R1_001.fq.gz","").split("/"))[-1])


# Read 1 / read 2 markers, each style's mates alike (#145).
_STYLES = (("_1", "_2"), ("_R1_001", "_R2_001"))
_EXTENSIONS = (".fastq", ".fq")


def _read_of(path, gz):
	"""(prefix, style, extension, 1 or 2) if the file's name ends with a read marker, else None."""
	name = path.split("/")[-1]
	for style in _STYLES:
		for ext in _EXTENSIONS:
			ext = ext + ".gz" if gz else ext
			for read, marker in ((1, style[0]), (2, style[1])):
				if name.endswith(marker + ext):
					return name[:-len(marker + ext)], style, ext, read
	return None


def pair_reads(paths, gz=False):
	"""Pair the chosen read files by name (#145): `x_1.fastq` with `x_2.fastq`, `x_R1_001.fq` with
	`x_R2_001.fq`, and so on (with gz=True, the gzipped names). A file counts only if its name ends
	with a marker; mates share the prefix, the style and the extension, and may be in different
	folders (a mate in the same folder is preferred). Returns (pairs sorted by read-1 path, problems):
	each problem one line starting with the files it is about, in path order. Problems: a name that
	isn't a read 1 or read 2 name, a read 1 with no read 2, a read 2 with no read 1, and two pairs
	giving one sample (get_prefix), whose outputs would overwrite each other's."""
	problems = []
	reads = {}
	for path in paths:
		found = _read_of(path, gz)
		if found is None:
			problems.append("%s: not a read 1 or read 2 name" % path)
			continue
		prefix, style, ext, read = found
		reads.setdefault((prefix, style, ext), {1: [], 2: []})[read].append(path)

	pairs = []
	for (prefix, style, ext), mates in reads.items():
		ones, twos = sorted(mates[1]), sorted(mates[2])
		for one in list(ones):   # a mate in the same folder first
			folder = one.rsplit("/", 1)[0] if "/" in one else ""
			two = next((t for t in twos if (t.rsplit("/", 1)[0] if "/" in t else "") == folder), None)
			if two is not None:
				pairs.append((one, two))
				ones.remove(one)
				twos.remove(two)
		pairs.extend(zip(ones, twos))
		for one in ones[len(twos):]:
			problems.append("%s: a read 1 with no read 2 (%s)" % (one, prefix + style[1] + ext))
		for two in twos[len(ones):]:
			problems.append("%s: a read 2 with no read 1 (%s)" % (two, prefix + style[0] + ext))

	samples = {}
	for one, _ in pairs:
		samples.setdefault(get_prefix(one, gz=gz), []).append(one)
	for sample, ones in samples.items():
		if len(ones) > 1:
			count = "two" if len(ones) == 2 else str(len(ones))
			problems.append("%s: %s pairs giving the same sample, %s" % (", ".join(sorted(ones)), count, sample))
	return sorted(pairs), sorted(problems)


def accepted_names(gz=False):
	"""The read pair names pair_reads accepts, for the window's dialog when a selection is refused."""
	gz = ".gz" if gz else ""
	return "Accepted names:\n" + "\n".join(
		"<sample>%s%s%s   <sample>%s%s%s" % (one, ext, gz, two, ext, gz)
		for one, two in _STYLES for ext in _EXTENSIONS)
