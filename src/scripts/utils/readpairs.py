"""Read pair names shared by the modules that take paired FASTQ files (#133, #134, #135; gzipped, #137)."""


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
