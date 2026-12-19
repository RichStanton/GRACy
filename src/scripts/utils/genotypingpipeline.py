"""The genotyping pipeline, run without a window (#134, ADR-0007).

`genotype_batch` runs a batch of read pairs; `genotype_sample` runs one. They take the pairs (paths of
read 1 and read 2, paired by the caller) and the **run settings** (`RunSettings`), report progress
through a `log` callable (default `print`), and `genotype_batch` returns `batch.SampleResult`s. The
genotyping window (`genotypingQt.py`) is a thin layer over them; the smoke harness and scripts call
them directly. Nothing here imports Qt or matplotlib (Biopython's SeqIO brings numpy itself, #193). The genotype plot is `genotypeplot.py`.

The pipeline was moved here from the window's `runGenotyping` without changing its logic (#134): the
sample's steps are still one function, and it still works with relative paths in the **scratch
folder**, which it changes into and gives back. Its outputs go to the **batch folder**.
"""

import datetime
import math
import os
import random as rd
import shutil
import traceback
from collections import namedtuple
from dataclasses import dataclass

from Bio import SeqIO
from Bio.Seq import Seq

# GRACy's bundled conda bins must be on PATH before any tool runs (#33). See toolpath.py.
from toolpath import ensure_tool_path
# Tools run through the command runner (#47, ADR-0004): a failure raises and fails that sample.
from toolrunner import ToolRunner, SampleLog, remove_files
# Each sample's reads are checked before any tool reads them (#86, ADR-0006).
from fastqcheck import check_pair
from alignment import align_pe
from shellfree import average_depth, count_lines   # was `samtools depth | awk` (shared with reads filtering, #46)
import batch
from readpairs import get_prefix


def collectKmers(sequence, kmerLength):
	"""Return the successive kmerLength-mers of sequence, left to right.

	Both read-loading loops share this so k-mer enumeration always tracks the
	kmerLength derived from the database. BUG-3 (issue #4): the dedupFile2 loop
	previously hardcoded a fixed length of 17, so counts drifted silently
	whenever kmerLength was not 17.
	"""
	return [sequence[a:a + kmerLength] for a in range(0, len(sequence) - kmerLength + 1)]


def _wanted_kmers(geneKmers):
	"""The k-mers a lookup can ask for: the database's, and their reverse complements (so whichever
	form jellyfish prints is covered)."""
	wanted = set()
	for kmers in geneKmers.values():
		for kmer in kmers:
			wanted.add(kmer)
			wanted.add(str(Seq(kmer).reverse_complement()))
	return wanted


def _reads_kmers(files, wanted, kmerLength, log=None):
	"""The reads of each file, and their reverse complements, by k-mer: read 1's file first; only the
	`wanted` k-mers (#175). Each kept k-mer has the reads it had in the full index, in the same order.
	The full index (every k-mer of every read, in both orientations) was millions of keys, which the
	garbage collector walked while the genotyping window waited (the stalls); only these are looked up."""
	readsKmer = {}
	for readsFile in files:
		if log is not None:
			log("Loading kmers for sequences in "+readsFile+" into memory....")
		for seq_record in SeqIO.parse(readsFile,"fastq"):
			readId = str(seq_record.id)
			for sequence in (str(seq_record.seq), str(seq_record.seq.reverse_complement())):
				for kmer in collectKmers(sequence,kmerLength):
					if kmer in wanted:
						if not kmer in readsKmer:
							readsKmer[kmer] = []
						readsKmer[kmer].append(readId)
	return readsKmer


# The 13 hypervariable genes, in the order each sample's ID card lists them.
orderedHyperLoci = ["rl5a","rl6","rl12","rl13","ul1","ul9","ul11","ul20","ul73","ul74","ul120","ul139","ul146"]


# A likely mixed infection (#237): what likely_mixed found in an ID card. `genes` holds every gene with
# two or more genotypes, in the card's order, each as (gene, [(genotype, share), ...] largest share first),
# including those under the rule; `flag` is whether enough of them pass it.
Mixed = namedtuple("Mixed", "flag genes qualifying")


def likely_mixed(id_card, min_genes=2, min_share=0.10):
	"""Whether a sample's ID card (its text) shows a likely mixed infection: at least `min_genes` genes
	each with a second genotype whose share is at least `min_share` (#237). Any genes: a mixture needn't
	show in the same ones. `qualifying` lists the genes that pass, as `genes` does."""
	genes = []
	for line in id_card.splitlines():
		fields = line.rstrip("\n").split("\t")
		calls = [(fields[i], float(fields[i + 1])) for i in range(1, len(fields) - 3, 4)]
		if len(calls) >= 2:
			genes.append((fields[0], sorted(calls, key=lambda c: -c[1])))
	qualifying = [(gene, calls) for gene, calls in genes if calls[1][1] >= min_share]
	return Mixed(len(qualifying) >= min_genes, genes, qualifying)


# One genotype's evidence in one gene: the reads its k-mers matched, its k-mers found (each in more
# than min_reads reads) and its k-mers in the database (#254).
Call = namedtuple("Call", "genotype reads kmers db_kmers")


def coverage(call):
	"""A call's k-mer coverage: the fraction of its genotype's database k-mers found (#254)."""
	return float(call.kmers) / call.db_kmers if call.db_kmers else 0.0


def reads_per_kmer(call):
	"""A call's matching reads over however many of its genotype's k-mers they matched (#406)."""
	return float(call.reads) / call.kmers if call.kmers else 0.0


def judge_calls(calls, min_share, min_coverage, min_kmers, unsupported_ratio, unsupported_coverage):
	"""A gene's calls as its ID card line holds them, and those dropped, by rule: (kept, dropped,
	unsupported, low_share).

	A call must first have a k-mer coverage of at least `min_coverage`, and at least `min_kmers` k-mers,
	or all of a genotype's that has fewer (#254); `dropped` holds those that don't. A call left beside
	the gene's main call is then **unsupported** when its **reads per k-mer** is at least
	`unsupported_ratio` times that call's *and* its k-mer coverage is at most `unsupported_coverage`:
	its share rests on a couple of k-mers rather than on the genotype (#406). `unsupported` holds those.
	Each one left must then hold at least `min_share` of their reads (#292); `low_share` holds those
	that don't, as (call, share). Kept: (genotype, share, the kept calls' reads, kmers), each share over
	the kept calls' reads. A genotype with no reads was never a call. The sample's coverage plays no
	part: it used to set how many reads a call needed, so the same mixture was called differently at two
	depths."""
	called = [c for c in calls if c.reads > 0]
	enough = [c for c in called if coverage(c) >= min_coverage and c.kmers >= min(min_kmers, c.db_kmers)]
	dropped = [c for c in called if c not in enough]
	supported = _supported(enough, unsupported_ratio, unsupported_coverage)
	unsupported = [(c, _ratio(c, enough)) for c in enough if c not in supported]
	found = sum(c.reads for c in supported)
	kept = [c for c in supported if float(c.reads) / found >= min_share]
	low_share = [(c, float(c.reads) / found) for c in supported if c not in kept]
	total = sum(c.reads for c in kept)
	return [(c.genotype, float(c.reads) / total, total, c.kmers) for c in kept], dropped, unsupported, low_share


def _main(calls):
	"""The gene's main call: the one its reads mostly matched (#406). Its share is the largest too."""
	return max(calls, key=lambda c: c.reads)


def _ratio(call, calls):
	"""How many times the gene's main call's reads per k-mer this call's is (#406)."""
	measure = reads_per_kmer(_main(calls))
	return reads_per_kmer(call) / measure if measure else 0.0


def _supported(calls, ratio, max_coverage):
	"""`calls` less those unsupported beside the gene's main call, the one with the most reads (#406).
	The main call is the measure, so it is never unsupported, and nor is a gene's only call."""
	if len(calls) < 2 or not reads_per_kmer(_main(calls)):
		return list(calls)
	main = _main(calls)
	return [c for c in calls
	        if c is main or not (_ratio(c, calls) >= ratio and coverage(c) <= max_coverage)]


def _below(call, settings):
	"""What a dropped call fell short of (#254): the coverage bar, the k-mer floor, or both."""
	short = []
	if coverage(call) < settings.min_kmer_coverage:
		short.append(str(settings.min_kmer_coverage))
	if call.kmers < min(settings.min_kmers, call.db_kmers):
		short.append("%d k-mers" % settings.min_kmers)
	return " and ".join(short)


def _shares(calls, sep):
	return sep.join("%s %.2f" % call for call in calls)


def mixed_warning(mixed):
	"""The sample's warning phrase for a likely mixed infection (#237), or None. Names each gene that
	passes the rule with its genotypes' shares."""
	if not mixed.flag:
		return None
	return "likely mixed infection: %d genes with 2+ genotypes (%s)" % (
		len(mixed.qualifying), ", ".join("%s %s" % (gene, _shares(calls, "/")) for gene, calls in mixed.qualifying))


def thin_warnings(avg_coverage, id_card, low_coverage, min_genes, breadth=1.0, min_breadth=0.0):
	"""The warnings for a sample too thin to trust (#293): an average coverage below `low_coverage`, and
	`min_genes` or more genes with no call on its ID card (its text), whatever the average, which is over
	covered bases only. One or two can be normal: some strains lack a gene, or have an unknown version.
	And a **breadth** (the share of Merlin at least one read covers) below `min_breadth` (#409): the part
	no read reaches can't be genotyped, and the average can't show it."""
	warnings = []
	if avg_coverage < low_coverage:
		# Rounded down: 39.98 as "40.0" would read as not below 40.
		warnings.append("low coverage (%.1f-fold, below %s): genotypes, or a second strain, could be missed"
		                % (math.floor(avg_coverage*10)/10, low_coverage))
	if breadth < min_breadth:
		# Rounded down, as the average: 84.99% as "85%" would read as not below the bar. Merlin is named,
		# and the range a fully sequenced sample reaches, because against Merlin it is never 100%: reads
		# from a strain unlike it don't align in the hypervariable genes.
		warnings.append("low breadth: reads cover %d%% of Merlin (a fully sequenced sample: over 90%%); "
		                "genes in the rest could have no call, or a call on few k-mers" % math.floor(breadth*100))
	genes = [line.split("\t") for line in id_card.splitlines()]
	no_call = [fields[0] for fields in genes if len(fields) == 1]
	if len(no_call) >= min_genes:
		warnings.append("no call in %d of %d genes (%s)" % (len(no_call), len(genes), ", ".join(no_call)))
	return warnings


def weak_survivor_warnings(survivors, min_coverage):
	"""The sample's warning for a gene an unsupported call was dropped from whose remaining main call
	rests on less than `min_coverage` of its own k-mers (#406), or none. `survivors` is (gene, call) per
	gene a call was dropped from. Dropping recomputes the gene's shares, so what is left can read 1.00
	on a fraction of its genotype: the ID card can't show that, holding matched k-mers but not how many
	the genotype has."""
	thin = [(gene, call) for gene, call in survivors if coverage(call) < min_coverage]
	if not thin:
		return []
	return ["thin evidence where a genotype was dropped: %d gene%s (%s)" % (
		len(thin), "" if len(thin) == 1 else "s",
		", ".join("%s %s on %d of %d k-mers" % (gene, call.genotype, call.kmers, call.db_kmers)
		          for gene, call in thin))]


def mixed_log_lines(mixed, min_genes, min_share):
	"""The sample log's lines on genes with 2+ genotypes (#237): every one, with its shares, and the
	rule's verdict. Nothing when there are none, so a single-strain sample's log is as before."""
	if not mixed.genes:
		return ""
	verdict = "likely mixed infection" if mixed.flag else "not a likely mixed infection"
	head = "Genes with 2+ genotypes (%s: at least %d genes with a second genotype at %.2f or more):\n" % (
		verdict, min_genes, min_share)
	return head + "".join("  %s: %s\n" % (gene, _shares(calls, ", ")) for gene, calls in mixed.genes)


# The genotyping reference's length (fastaFiles/hcmv_genome.fasta, Merlin): the breadth is the positions
# samtools depth reports (those at least one read reaches) over it, as reads filtering's (#409).
MERLIN_LENGTH = 235646

# jellyfish count's -s is only the hash's initial size: jellyfish doubles it in memory as it fills
# (nothing spills to disk without --disk), so it changes memory and a little time, never the counts.
# It was 6G, which peaked at ~9 GB per count (#149); 100M peaks well under 1 GB on the smoke reads, and a
# large clinical sample (~130 M distinct 17-mers) needs one doubling, ~0.7 GB. Since #249 one count
# covers both mates: on a 5.98 M-pair clinical sample it peaks at 1.08 GB (as R2's own count did).
JELLYFISH_HASH_SIZE = "100M"
# Both mates' k-mer counts (#249): the queries read it; removed with the sample's other *.jf.
KMER_COUNTS = "mer_counts.jf"


@dataclass(frozen=True)
class RunSettings:
	"""How a batch runs: what the window's fields set (#134). The pairs are the batch's other input."""
	batch_dir: str              # the batch folder: every sample's outputs ("Output folder"; made absolute)
	db_file: str                # the k-mer database, a full path (the window: kmerDB/ + the name entered)
	min_reads: int              # a k-mer counts only when more than this many reads hold it
	threads: int                # jellyfish count -t and bowtie2 -p (#149)
	installation_directory: str
	scratch_dir: str            # the scratch folder: the pipeline works here, with relative paths
	# A likely mixed infection (#237): at least this many genes, each with a second genotype at this
	# share or more. Not in the window; calibrated on known single-strain and mixed samples.
	mixed_min_genes: int = 2
	mixed_min_share: float = 0.10
	# A call is kept only on enough of its genotype's own k-mers (#254): a k-mer coverage of at least
	# min_kmer_coverage, and at least min_kmers of them (all, for a genotype with fewer). Not in the
	# window. Set low, so low-proportion variants still show: 0.01 keeps every real minor of a smoke
	# mixture down to 5% (the lowest at 0.017) and drops calls on 2-7 k-mers of hundreds (#254).
	min_kmer_coverage: float = 0.01
	min_kmers: int = 2
	# A minor call is unsupported, and dropped, when its reads per k-mer is at least unsupported_ratio
	# times the gene's main call's and its k-mer coverage is at most unsupported_coverage (#406). Not in
	# the window. Among the calls the rule can reach (coverage at or under the bar), genuine minors reach
	# 3.4 times the main call's and the artefacts start at 7.8, so 5 sits between them.
	unsupported_ratio: float = 5.0
	unsupported_coverage: float = 0.10
	# A gene an unsupported call was dropped from warns when the main call left holds less than this of
	# its own k-mers (#406). Not in the window. 21 of 24 clinical samples have every main call on all of
	# them, so 0.50 is well clear of normal.
	weak_survivor_coverage: float = 0.50
	# The smallest share of a gene's reads a genotype is reported at (#292): 0 to 1, and 0 reports all.
	# In the window. 0.01 keeps every real minor of the 30%, 10% and 5%
	# smoke mixtures (the lowest share, 0.017, is in the 10% one); 0.02 would drop two.
	min_share: float = 0.01
	# A thin sample (#293) is warned of below this average coverage, or with this many genes with no call.
	# Not in the window. 40 is the lowest coverage tested at which a 20% second strain is still flagged;
	# the strain is missed long before any gene loses its call.
	low_coverage: float = 40
	no_call_min_genes: int = 3
	# A sample whose reads reach less than this share of Merlin is warned of (#409), whatever its average.
	# Not in the window. A 24-sample clinical run: 60-78% for the three samples with parts unsequenced,
	# 94-99% for the rest (never 100%: divergent hypervariable genes don't align), so 0.85 sits between.
	min_breadth: float = 0.85


# A problem with the inputs, as the window's Warning dialog shows it: its text and detail text.
Problem = namedtuple("Problem", "text detail")


def check_inputs(pairs, settings):
	"""The checks made before a batch runs, in order; returns their problems (none: good to run)."""
	problems = []
	if not pairs:
		problems.append(Problem("No fastq files has been selected.",
		                        "You should select at least one paired end reads dataset.\n "))
	if settings.batch_dir.strip() == "":   # a blank entry: no folder chosen (#150)
		problems.append(Problem("An output folder should be selected.",
		                        "You should open the folder where all the produced output files will be saved"))
	if os.path.basename(settings.db_file) == "":   # the window's database name was empty
		problems.append(Problem("A kmer database should be selected.",
		                        "You should open the file containing the Kmer database (usually mainDB_seqs_filtered.txt within the GRACy the distribution"))
	elif not os.path.isfile(settings.db_file):   # a typo'd or moved database failed every sample late (#151)
		problems.append(Problem("The kmer database file can't be found.",
		                        "There is no file at %s.\nChoose the database with \"Change DB\"." % settings.db_file))
	if settings.threads < 1:   # jellyfish -t and bowtie2 -p need at least one (#149)
		problems.append(Problem("The number of threads should be at least 1.",
		                        "Number of threads is %d. Nothing was run." % settings.threads))
	if not 0 <= settings.min_share <= 1:   # a percentage, say (#292); NaN fails this too
		problems.append(Problem("Minimum genotype share must be between 0 and 1 (0.01 is 1%)",
		                        "Minimum genotype share is %s. Nothing was run." % settings.min_share))
	return problems


def _genotype_sample(dataset, ctx, settings, log, outputFolder):
	"""One sample's steps, in the scratch folder; its ID card and logs go to outputFolder."""
	installationDirectory = settings.installation_directory
	dbfile = settings.db_file

	read1 = dataset[0]
	read2 = dataset[1]

	#Extract path and files info
	inputPath =  '/'.join(read1.split('/')[0:-1])
	fileRoot1 = ((read1.split("/"))[-1])
	if fileRoot1[-2:] == "fq":
		fileRoot1 = fileRoot1[:-3]
	else:
		fileRoot1 = fileRoot1[:-6]

	fileRoot2 = ((read2.split("/"))[-1])
	if fileRoot2[-2:] == "fq":
		fileRoot2 = fileRoot2[:-3]
	else:
		fileRoot2 = fileRoot2[:-6]

	# As the window lists it (#294: was fileRoot1[:-2], so S12_R1_001 gave S12_R1_0).
	sampleRoot = get_prefix(os.path.basename(read1)) or fileRoot1
	ctx.name = sampleRoot
	# All samples share the output folder, so the FAILED marker is named per sample. The
	# logs are written there directly (they survive a failure); the IDCard is moved there
	# only when the sample succeeds.
	ctx.sample_dir = outputFolder
	ctx.marker_name = fileRoot1+"_FAILED"
	remove_files(os.path.join(outputFolder, ctx.marker_name))   # a re-run starts without the old marker
	outfile = open(fileRoot1+"_IDCard.txt","w")
	ctx.files.append(outfile)
	logFile = open(os.path.join(outputFolder, fileRoot1+"_logFile.txt"),"w")
	ctx.files.append(logFile)
	ctx.logFile = logFile
	toolsLog = os.path.join(outputFolder, fileRoot1+"_tools.log")
	open(toolsLog, "w").close()
	runner = ToolRunner(installationDirectory, log=SampleLog(logFile, toolsLog))
	ctx.stage = "input check"
	check_pair(read1, read2)
	now = datetime.datetime.now()
	logFile.write("Genotyping sample "+sampleRoot+"  started at "+now.strftime("%H:%M")+"\n")

	fileList = "list"+str(rd.randint(0,1000000))+".txt"
	listFile = open(fileList,"w")
	listFile.write(read1+"\n"+read2+"\n")
	listFile.close()

	#Perform deduplication
	now = datetime.datetime.now()
	logFile.write("Deduplication for dataset "+fileRoot1+"  started at "+now.strftime("%H:%M")+"\n")

	log("Genotyping dataset "+fileRoot1+"/"+fileRoot2+"\n")

	log("Performing deduplication....")

	dedupFile1 = fileRoot1+"_noDup_1.fq"
	dedupFile2 = fileRoot2+"_noDup_2.fq"
	ctx.stage = "deduplication"
	runner.run("fastuniq", "-i", fileList, "-t", "q", "-o", dedupFile1, "-p", dedupFile2)
	remove_files(fileList)

	now = datetime.datetime.now()
	logFile.write("Deduplication for dataset "+sampleRoot+"  ended at "+now.strftime("%H:%M")+"\n\n")

	#******************* Calculate average coverage for deduplicated reads   **************
	now = datetime.datetime.now()
	logFile.write("Reference coverage calculation for dataset "+sampleRoot+"  started at "+now.strftime("%H:%M")+"\n")

	log("Performing reference alignment....")

	ctx.stage = "reference coverage"
	def alignmentProgress(step):
		if step in ("view", "sort"):
			log("Converting sam to bam...." if step == "view" else "Sorting bam....")
	# The shared chain (#13), with the run's threads (#149: was bowtie2's default, one thread).
	align_pe(runner, installationDirectory+"src/scripts/genotyping/fastaFiles/hcmvReference", dedupFile1, dedupFile2, "alignmenthsbfy43223", threads=str(settings.threads), progress=alignmentProgress)

	log("Calculating average coverage....")

	# Was `samtools depth | awk` into avCoverage.txt; the average is now taken in Python.
	runner.run("samtools", "depth", "alignmenthsbfy43223_sorted.bam", stdout="alignmenthsbfy43223.depth")

	avCov = average_depth("alignmenthsbfy43223.depth")
	breadth = count_lines("alignmenthsbfy43223.depth") / MERLIN_LENGTH
	if avCov is None:
		# A negative sample, not a failure (#289): an ID card with no genotypes, and a warning.
		warning = batch.NO_HCMV_READS+" (Merlin)"
		ctx.warnings.append(warning)
		ctx.no_reads = batch.NO_HCMV_READS
		logFile.write("WARNING: "+warning+"\n")
		log("Warning: "+warning+"\n")
		outfile.write("".join(gene+"\n" for gene in orderedHyperLoci))
		outfile.close()
		remove_files("alignmenthsbfy43223.*")
		_finish(fileRoot1, dedupFile1, dedupFile2, logFile, outputFolder)
		return

	# The average leaves out the positions no read reaches, so the breadth goes beside it (#409); rounded
	# down, as the warning, so a warned sample never shows 85.0%.
	coverageLines = ("Average coverage, over the reference positions reads reach: "+str(avCov)+"\n"
	                 "Breadth (Merlin covered by at least one read): %.1f%%\n" % (math.floor(breadth*1000)/10))
	log(coverageLines)
	logFile.write(coverageLines)

	remove_files("alignmenthsbfy43223.*", fileList)
	now = datetime.datetime.now()
	logFile.write("Reference coverage calculation for dataset "+sampleRoot+"  ended at "+now.strftime("%H:%M")+"\n\n")

	#Collect kmers from database
	geneKmers = {}
	kmerdbfile = open(dbfile)
	kmerdbfile.readline()
	while True:
		line = kmerdbfile.readline().rstrip()
		if not line:
			break
		fields = line.split("\t")
		if not (fields[0],fields[1]) in geneKmers:
			geneKmers[(fields[0],fields[1])] = []
			kmerseqs = fields[2].split(",")
			for item in kmerseqs:
				if not len(item) == 0:
					kmerLength = len(item)
					geneKmers[(fields[0],fields[1])].append(item)

	overallGeneInfo = {}

	log("Calculating kmer frequencies for files "+dedupFile1+" and "+dedupFile2+"....")

	ctx.stage = "k-mer counting"
	# Both mates in one count (#249). Each mate had its own count, then `jellyfish merge`, which refuses
	# two hashes of different sizes: a sample whose mates' hashes doubled differently (R2's sequencing
	# errors add distinct k-mers) failed here. One count gives the same counts, with no merge to break.
	# It also stays marked canonical (-C), which the merge's output was not: a query found a database
	# k-mer only if it was written in canonical form, so about half were never counted. Now each is
	# counted whichever strand the database holds it on, and more k-mers match than before.
	runner.run("jellyfish", "count", "-m", "17", "-s", JELLYFISH_HASH_SIZE, "-t", str(settings.threads), "-C", dedupFile1, dedupFile2, "-o", KMER_COUNTS)

	# Only the database's k-mers are looked up (#175: every k-mer was kept); read 1's file first.
	readsKmer = _reads_kmers((dedupFile1, dedupFile2), _wanted_kmers(geneKmers), kmerLength, log)

	ctx.stage = "genotyping"
	now = datetime.datetime.now()
	logFile.write("Genotyping for dataset "+sampleRoot+"  started at "+now.strftime("%H:%M")+"\n")

	# Each gene an unsupported call was dropped from, with the main call left (#406): a sample warning.
	survivors = []

	#Start searching for signatures
	for gene in orderedHyperLoci:

		log("Genotyping gene "+gene+" for sample "+sampleRoot+"....")

		matchedReads = {}
		#Collect specific kmers for the genotypes of this gene
		specificKmerGroup = {}
		for item in geneKmers:
			if item[0] == gene:
				if not item[1] in specificKmerGroup:
					specificKmerGroup[item[1]] = []
				for seqs in geneKmers[item]:
					specificKmerGroup[item[1]].append(seqs)

		calls = []
		for gr in specificKmerGroup:

			if not gr in matchedReads:
				matchedReads[gr] = set()

			numMatchedKmers = 0

			runner.run("jellyfish", "query", KMER_COUNTS, *specificKmerGroup[gr], stdout="counts.txt")

			countFile = open("counts.txt")

			while True:
				countLine = countFile.readline().rstrip()
				if not countLine:
					break
				countFields = countLine.split(" ")
				if int(countFields[1])>settings.min_reads:
					numMatchedKmers +=1
					for item in readsKmer[countFields[0]]:
						matchedReads[gr].add(item)
			countFile.close()
			call = Call(gr, len(matchedReads[gr]), numMatchedKmers, len(set(specificKmerGroup[gr])))
			# With its k-mers (#409): the ID card holds those matched, not how many the genotype has, so a
			# share of 1.00 on 3 of 132 k-mers could be seen nowhere.
			logFile.write("%s\tFor genotype %s there are %d reads matching, on %d of %d k-mers (k-mer coverage %.3f)\n"
			              % (gene, gr, call.reads, call.kmers, call.db_kmers, coverage(call)))
			calls.append(call)

		# Kept only on enough of the genotype's own k-mers (#254), with its share backed by them (#406),
		# and on enough of the gene's reads (#292).
		kept, dropped, unsupported, low_share = judge_calls(
			calls, settings.min_share, settings.min_kmer_coverage, settings.min_kmers,
			settings.unsupported_ratio, settings.unsupported_coverage)
		lines = ["%s: %s dropped, k-mer coverage %.3f (%d of %d k-mers), below %s"
		         % (gene, call.genotype, coverage(call), call.kmers, call.db_kmers, _below(call, settings))
		         for call in dropped]
		lines += ["%s: %s dropped, unsupported: %.1f times the gene's main call's reads per k-mer, "
		          "on %d of %d k-mers" % (gene, call.genotype, ratio, call.kmers, call.db_kmers)
		          for call, ratio in unsupported]
		# Rounded down: 0.0096 as "0.010" would read as not below 0.01.
		lines += ["%s: %s dropped, share %.3f, below %s"
		          % (gene, call.genotype, math.floor(share*1000)/1000, settings.min_share) for call, share in low_share]
		for line in lines:   # in the log file and the window
			logFile.write(line+"\n")
			log(line)

		# Dropping a call recomputes the gene's shares, so what is left can read 1.00 on a fraction of
		# its genotype's k-mers: the sample is warned where it does (#406).
		if unsupported and kept:
			by_genotype = {c.genotype: c for c in calls}
			survivors.append((gene, _main([by_genotype[gr] for gr, _share, _total, _kmers in kept])))

		outfile.write(gene)

		for gr, percentage, totCount, kmers in kept:
			outfile.write("\t"+gr+"\t"+str(percentage)+"\t"+str(totCount)+"\t"+str(kmers))

			log("Found signature for genotype "+gr+" with a percentage of "+(str(percentage*100))[:5]+"%\n")

		outfile.write("\n")

	outfile.close()
	with open(fileRoot1+"_IDCard.txt") as card:
		idCard = card.read()
	for warning in (thin_warnings(avCov, idCard, settings.low_coverage, settings.no_call_min_genes,
	                              breadth, settings.min_breadth)
	                + weak_survivor_warnings(survivors, settings.weak_survivor_coverage)):
		ctx.warnings.append(warning)
		logFile.write("WARNING: "+warning+"\n")
		log("Warning: "+warning+"\n")
	# A likely mixed infection, from the finished ID card (#237): a warning, and every gene with 2+
	# genotypes in the log. The ID card itself is unchanged.
	mixed = likely_mixed(idCard, settings.mixed_min_genes, settings.mixed_min_share)
	logFile.write(mixed_log_lines(mixed, settings.mixed_min_genes, settings.mixed_min_share))
	warning = mixed_warning(mixed)
	if warning:
		ctx.warnings.append(warning)
		log("Warning: "+warning+"\n")

	_finish(fileRoot1, dedupFile1, dedupFile2, logFile, outputFolder)


def _finish(fileRoot1, dedupFile1, dedupFile2, logFile, outputFolder):
	"""A completed sample's last steps: close its log, clear the scratch folder, deliver its ID card."""
	now = datetime.datetime.now()
	logFile.write("Genotyping sample "+fileRoot1+"  ended at "+now.strftime("%H:%M")+"\n")
	logFile.close()
	remove_files(dedupFile1, dedupFile2, "*.jf")
	remove_files("alignmenthsbfy43223_sorted.bam", "null", "counts.txt")
	shutil.move(fileRoot1+"_IDCard.txt", os.path.join(outputFolder, fileRoot1+"_IDCard.txt"))


def genotype_sample(pair, settings, log=print):
	"""Genotype one read pair: its ID card goes to settings.batch_dir. Works in settings.scratch_dir.
	Raises whatever made the sample fail, after closing its files. Gives the caller's working
	directory back either way."""
	ensure_tool_path(settings.installation_directory)
	outputFolder = os.path.abspath(settings.batch_dir)
	os.makedirs(outputFolder, exist_ok=True)
	ctx = batch.SampleContext(os.path.basename(pair[0]))
	here = os.getcwd()
	try:
		os.chdir(settings.scratch_dir)
		_genotype_sample(pair, ctx, settings, log, outputFolder)
	finally:
		ctx.close()
		os.chdir(here)


def genotype_one(pair, settings, log=print):
	"""Genotype one read pair as the batch does, and return its batch.SampleResult (#234): a failed
	sample gets its <sample>_1_FAILED marker and a log line, and doesn't raise; a completed one keeps
	its warnings. The inputs aren't checked here (check_inputs). Works in settings.scratch_dir and
	gives the caller's working directory back."""
	outputFolder = os.path.abspath(settings.batch_dir)
	os.makedirs(outputFolder, exist_ok=True)
	ctx = batch.SampleContext(os.path.basename(pair[0]))
	here = os.getcwd()
	try:
		os.chdir(settings.scratch_dir)
		_genotype_sample(pair, ctx, settings, log, outputFolder)
		return batch.record_success(ctx)
	except Exception as exc:   # not KeyboardInterrupt / SystemExit: those still stop the run
		result = batch.record_failure(ctx, exc, traceback.format_exc())
		log("\n\nSample "+ctx.name+" FAILED in stage "+ctx.stage+": "+batch.short_reason(exc)+"\n")
		return result
	finally:
		ctx.close()
		os.chdir(here)


def genotype_batch(pairs, settings, log=print, on_sample=None):
	"""Genotype every read pair in turn, in sorted order; return one batch.SampleResult each
	(ADR-0004 decision 2).

	The inputs are checked first (check_inputs): with any problem, ValueError lists them all and
	nothing runs or is written. A sample that fails gets a <sample>_1_FAILED marker and an ok=False
	result, and the batch moves on. At the end batch_summary.txt is written to the batch folder.
	`on_sample(pair)` is called as each sample starts, before anything else. Works in
	settings.scratch_dir and gives the caller's working directory back.
	"""
	problems = check_inputs(pairs, settings)
	if problems:
		raise ValueError("\n".join(p.text for p in problems))
	ensure_tool_path(settings.installation_directory)

	outputFolder = os.path.abspath(settings.batch_dir)
	os.makedirs(outputFolder, exist_ok=True)
	here = os.getcwd()
	try:
		os.chdir(settings.scratch_dir)
		workingDirectory = os.getcwd()
		datasets = sorted(pairs)

		numDatasets = len(datasets)

		results = []
		for dataset in datasets:
			# Every sample starts from the batch's folder, and one failed sample never stops the batch.
			os.chdir(workingDirectory)
			if on_sample is not None:
				on_sample(dataset)
			results.append(genotype_one(dataset, settings, log))
		os.chdir(workingDirectory)

		log("\n\nGenotyping complete!")
		summary = batch.format_summary(results)
		batch.write_summary(outputFolder, results)
		print(summary)
		return results
	finally:
		os.chdir(here)
