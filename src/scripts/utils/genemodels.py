"""The genes of an annotation (GFF) on its genome, for SNP calling (#330).

`read_genes` reads each gene's exons, and `Gene` gives its bases and the place of a genome position in
it. `matching_genes` compares them with the coding sequences file, which shows whether the three files
belong together. Nothing here runs a tool, or loads Biopython: that brings numpy, and the pipelines' modules
must import without it.
"""

import re

STOP_CODONS = ("TAA", "TAG", "TGA")
_COMPLEMENT = str.maketrans("ACGTRYKMBVDHacgtrykmbvdh", "TGCAYRMKVBHDtgcayrmkvbhd")   # N, S and W are their own


def complement(bases):
	"""Each base's complement, in the same order."""
	return bases.translate(_COMPLEMENT)


class FilesDontMatch(Exception):
	"""The annotation and the coding sequences aren't the reference genome's."""


class Gene:
	"""A gene with coding sequence: its exons as (start, end), 1-based, in the order the gene is read."""

	def __init__(self, name, record, strand, exons):
		self.name, self.record, self.strand = name, record, strand
		# The minus strand is read from its highest exon down. The GFF may list them in any order.
		self.exons = sorted(exons, reverse=strand == "-")

	def place(self, position):
		"""Which base of the gene is at `position`, counting from 1; None outside its exons."""
		before = 0
		for start, end in self.exons:
			if start <= position <= end:
				return before + (end-position if self.strand == "-" else position-start) + 1
			before += end-start+1
		return None

	def sequence(self, genome):
		"""The gene's bases as it reads, from `genome` (see read_genome); None if it lies outside it."""
		bases = _record_for(self, genome)
		if bases is None or not all(1 <= start <= end <= len(bases) for start, end in self.exons):
			return None
		parts = [bases[start-1:end] for start, end in self.exons]
		if self.strand == "-":
			parts = [complement(part)[::-1] for part in parts]
		return "".join(parts)


def _record_for(gene, genome):
	"""The sequence the gene is on. A genome of one sequence needs no matching name, as before #330."""
	if len(genome) == 1:
		return next(iter(genome.values()))
	return genome.get(gene.record)


def read_genome(path):
	"""{name: sequence in capitals} of a FASTA file. The first of two records with one name counts."""
	genome, parts = {}, []   # lines before the first name, if any, are dropped
	with open(path) as fh:
		for line in fh:
			if line.startswith(">"):
				parts = []
				genome.setdefault((line[1:].split() or [""])[0], parts)
			else:
				parts.append("".join(line.split()).upper())
	return {name: "".join(parts) for name, parts in genome.items()}


def read_genes(gffPath):
	"""The genes of a GFF that have CDS lines, in its order. A gene's CDS lines follow its gene line, up to
	the next gene's. Pseudogenes and incomplete genes have none (GRACy writes misc_feature)."""
	genes, current = [], None
	with open(gffPath) as fh:
		for line in fh:
			fields = line.rstrip("\n").split("\t")
			if line.startswith("#") or len(fields) < 9:
				continue
			if fields[2] == "gene":
				name = re.search(r"(?:^|;)Name=([^;]+)", fields[8])
				current = (name.group(1), fields[0], fields[6], []) if name else None
				if current:
					genes.append(current)
			elif fields[2] == "CDS" and current:
				current[3].append((int(fields[3]), int(fields[4])))
	return [Gene(*gene) for gene in genes if gene[3]]


def matching_genes(genes, genome, cdsPath):
	"""(the names of the genes whose bases aren't their sequence in the coding sequences file, the names of
	those that aren't in it at all). Annotations made before #324 may lack a gene's stop codon there."""
	sequences = read_genome(cdsPath)
	differ, absent = [], []
	for gene in genes:
		bases, cds = gene.sequence(genome), sequences.get(gene.name)
		if cds is None:
			absent.append(gene.name)
		if cds is None or bases is None or not (bases == cds or (bases[:-3] == cds and bases[-3:] in STOP_CODONS)):
			differ.append(gene.name)
	return differ, absent


def check_files(referencePath, gffPath, cdsPath):
	"""Raise FilesDontMatch if fewer than half the annotation's genes have, on the reference genome, the
	sequence the coding sequences file gives them. Otherwise returns (how many genes there are, the names
	of those that differ)."""
	genes = read_genes(gffPath)
	differ, absent = matching_genes(genes, read_genome(referencePath), cdsPath)
	matching = len(genes)-len(differ)
	if 2*matching < len(genes):
		raise FilesDontMatch("the annotation and coding sequences don't belong to this reference genome: "
		                     "%d of %d genes match" % (matching, len(genes))
		                     + (" (%d aren't in the coding sequences file)" % len(absent) if absent else ""))
	return len(genes), differ
