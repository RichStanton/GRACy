"""Read pair names shared by the modules that take paired FASTQ files (#133; genotyping's copy is #134)."""


def get_prefix(a):
	"""The sample prefix of a read 1 file name: `s1_1.fastq`, `s1_R1_001.fastq`, `s1_1.fq` or
	`s1_R1_001.fq` (any folder) give `s1`. Decides the output names. None for any other name."""
	if "_1.fastq" in a:
		return ((a.replace("_1.fastq","").split("/")[-1]))
	if "R1_001.fastq" in a:
		return ((a.replace("_R1_001.fastq","").split("/"))[-1])
	if "_1.fq" in a:
		return ((a.replace("_1.fq","").split("/"))[-1])
	if "R1_001.fq" in a:
		return ((a.replace("_R1_001.fq","").split("/"))[-1])
