"""The SNP calling pipeline, run without a window (#135, ADR-0007).

`call_snps_batch` runs a batch of read pairs; `call_snps_sample` runs one. They take the pairs (paths of
read 1 and read 2, paired by the caller) and the **run settings** (`RunSettings`), report progress
through a `log` callable (default `print`), and `call_snps_batch` returns `batch.SampleResult`s. The
SNP calling window (`snpCallingQt.py`) is a thin layer over them; the smoke harness and scripts call
them directly. Nothing here imports Qt.

The pipeline was moved here from the window's `runTool` without changing its logic (#135): the
sample's steps are still one function, and it still works with relative paths in the **scratch
folder**, which it changes into and gives back. Its outputs go to the **batch folder**.
"""

import glob
import os
import shutil
import traceback
from collections import namedtuple
from dataclasses import dataclass

# GRACy's bundled conda bins must be on PATH before any tool runs (#33): tools are invoked by
# absolute path, but wrappers such as varscan shell out to a bare `java` internally. See toolpath.py.
from toolpath import ensure_tool_path
# Tools run through the command runner (#48, ADR-0004): a failure raises and fails that sample.
from toolrunner import ToolRunner, SampleLog, remove_files, remove_all
# Each sample's reads are checked before any tool reads them (#86, ADR-0006).
from fastqcheck import check_pair
from genemodels import check_files, read_genes
from alignment import PILEUP_PAIRS, bowtie2_index, align_pe
from polytails import trim_poly_tails
from readpairs import get_prefix
import batch
# How many reads lofreq can use at each base, and the warnings when too few (#338).
import usabledepth


def listFiles(pattern, dest):
	"""Was `ls PATTERN > DEST`: the matching paths, one per line, sorted."""
	with open(dest, "w") as fh:
		fh.write("".join(path+"\n" for path in sorted(glob.glob(pattern))))


def restore_reference(vcf_path, used, original):
	"""Put the user's reference back in lofreq's VCF header (#155). lofreq names the FASTA it was given,
	a copy in the temp folder, in ##reference= and in the -f of ##source=; only those lines change."""
	with open(vcf_path) as fh:
		lines = fh.readlines()
	for i, line in enumerate(lines):
		if not line.startswith("#"):
			break
		if line == "##reference=%s\n" % used:
			lines[i] = "##reference=%s\n" % original
		elif line.startswith("##source="):
			lines[i] = line.replace(" -f %s " % used, " -f %s " % original)
	with open(vcf_path, "w") as fh:
		fh.writelines(lines)


@dataclass(frozen=True)
class RunSettings:
	"""How a batch runs: what the window's fields set (#135). The pairs are the batch's other input."""
	threads: int                # bowtie2 -p and lofreq --pp-threads
	base_quality: int           # lofreq -q and -Q
	deduplication: bool         # mark duplicates with picard ("Perform deduplication": Yes)
	reference_fasta: str        # the reference genome the reads are aligned to
	annotation_gff: str         # its annotation (GFF)
	cds_fasta: str              # its coding sequences (FASTA): only to check that the files belong together (#330)
	batch_dir: str              # the batch folder: every sample's outputs ("Output folder"; made absolute)
	installation_directory: str
	scratch_dir: str            # the scratch folder: the pipeline works here, with relative paths


# A problem with the inputs, as the window's Warning dialog shows it: its text and detail text.
Problem = namedtuple("Problem", "text detail")


def check_inputs(pairs, settings):
	"""The checks made before a batch runs, in today's order; returns their problems (none: good to run)."""
	problems = []
	if settings.batch_dir.strip() == "":   # a blank entry: no folder chosen (#150)
		problems.append(Problem("An output folder should be selected.",
		                        "You should open the folder where all the produced output files will be saved"))
	if not pairs:
		problems.append(Problem("No fastq files has been selected.",
		                        "You should select at least one paired end reads dataset.\n "))
	if settings.reference_fasta == "":
		problems.append(Problem("A reference genome should be provided",
		                        "You should open the fasta formatted sequence file of the genome you are working on"))
	if settings.annotation_gff == "":
		problems.append(Problem("An annotation file should be provided",
		                        "You should open the gff formatted annotation file of the genome you are working on"))
	if settings.cds_fasta == "":
		problems.append(Problem("A CDS file should be provided",
		                        "You should open the fasta formatted coding sequence file of the genome you are working on"))
	return problems


def _call_snps_sample(dataset, ctx, settings, log, outputFolder, on_sample=None):
	"""One sample's steps, in the scratch folder; its results and logs go to outputFolder."""
	installationDirectory = settings.installation_directory
	referenceFile = settings.reference_fasta
	read1 = dataset[0]
	read2 = dataset[1]
	sampleName = get_prefix((dataset[0].split("/"))[-1])
	if on_sample is not None: on_sample(dataset)
	# All samples share the output folder, so the FAILED marker is named per sample. The logs are
	# written there directly (they survive a failure); results are moved there as before.
	ctx.name = sampleName
	ctx.sample_dir = outputFolder
	ctx.marker_name = sampleName+"_FAILED"
	remove_files(os.path.join(outputFolder, ctx.marker_name))   # a re-run starts without the old marker
	logFile = open(os.path.join(outputFolder, sampleName+"_logFile.txt"), "w")
	ctx.files.append(logFile)
	ctx.logFile = logFile
	toolsLog = os.path.join(outputFolder, sampleName+"_tools.log")
	open(toolsLog, "w").close()
	runner = ToolRunner(installationDirectory, log=SampleLog(logFile, toolsLog))
	ctx.stage = "input check"
	check_pair(read1, read2)
	# The files must be one genome's, or every effect is wrong (#330).
	genes, differ = check_files(referenceFile, settings.annotation_gff, settings.cds_fasta)
	checked = "%d of %d genes match their sequence in %s" % (genes-len(differ), genes, settings.cds_fasta)
	log("*  "+checked)
	logFile.write(checked+"\n")
	if differ:
		warning = "%d %s from the coding sequences file: %s" % (
			len(differ), "gene differs" if len(differ) == 1 else "genes differ", ", ".join(differ))
		logFile.write(warning+"\n")   # the batch summary points here
		ctx.warnings.append(warning)

	sampleTempFolder = sampleName+"_4864985345_tempFolder"
	os.makedirs(sampleTempFolder, exist_ok=True)
	ctx.stage = "reference index"
	bowtie2_index(runner, installationDirectory, referenceFile, "./"+sampleTempFolder+"/reference", quiet=True)

	log("Analising sample"+sampleName+"....")

	log("*  Reads quality filtering before alignment")

	log("*  *  Running Trimgalore....")

	if ".fastq" in read1:
		prefix1 = ((read1.split("/"))[-1]).replace(".fastq","")
		prefix2 = ((read2.split("/"))[-1]).replace(".fastq","")
	if ".fq" in read1:
		prefix1 = ((read1.split("/"))[-1]).replace(".fq","")
		prefix2 = ((read2.split("/"))[-1]).replace(".fq","")

	ctx.stage = "quality filtering"
	runner.run("trim_galore", "--path_to_cutadapt", runner.argv("cutadapt")[0], "--paired", "-q", "0", read1, read2, "-o", sampleTempFolder)

	log("*  *  Performing deduplication....")

	ctx.stage = "deduplication"
	with open(sampleTempFolder+"/inputFastUniq", "w") as fh:
		fh.write(sampleTempFolder+"/"+prefix1+"_val_1.fq\n"+sampleTempFolder+"/"+prefix2+"_val_2.fq\n")
	runner.run("fastuniq", "-i", sampleTempFolder+"/inputFastUniq", "-t", "q", "-o", sampleTempFolder+"/"+sampleName+"_trimmed_dedup_1.fastq", "-p", sampleTempFolder+"/"+sampleName+"_trimmed_dedup_2.fastq")

	log("*  Running Prinseq....")

	ctx.stage = "quality filtering (prinseq)"
	runner.run("prinseq-lite.pl", "-fastq", sampleTempFolder+"/"+sampleName+"_trimmed_dedup_1.fastq", "-fastq2", sampleTempFolder+"/"+sampleName+"_trimmed_dedup_2.fastq", "-min_qual_mean", "25", "-trim_qual_right", "30", "-trim_ns_right", "20", "-trim_qual_window", "5", "-trim_qual_step", "1", "-min_len", "80", "-out_bad", "null", "-out_good", sampleName+"_trimmed_dedup_pr")
	for path in sorted(glob.glob(sampleName+"_trimmed_dedup_pr*")):   # was `mv <sample>_trimmed_dedup_pr* ./<temp>`
		shutil.move(path, os.path.join(sampleTempFolder, os.path.basename(path)))
	# Only a read's poly-G/C tail is cut (#337): trimPolyN.py, which this replaced, cut 40 bases off every read.
	ctx.stage = "poly-G/C tails"
	cleaned = [sampleTempFolder+"/"+sampleName+"_trimmed_dedup_pr_%d.fastq" % n for n in (1, 2)]
	reads = [sampleTempFolder+"/"+sampleName+"_polytails_%d.fastq" % n for n in (1, 2)]
	trimmed = trim_poly_tails(cleaned[0], cleaned[1], reads[0], reads[1]).line()
	log("*  "+trimmed)
	logFile.write(trimmed+"\n")

	log("*  Reads alignment on reference")

	log("*  *  Performing alignment....")

	ctx.stage = "alignment"
	def alignmentProgress(step):
		if step == "view":
			log("*  *  Converting sam to bam....")
		elif step == "sort":
			log("*  *  Sorting bam....")
	# The shared chain (#13): bowtie2 -> sam -> bam -> sorted bam. Pairs up to 1,000 bases apart, and pairs whose
	# reads run past each other, are proper, so lofreq counts them (#344: with bowtie2's defaults it didn't).
	align_pe(runner, sampleTempFolder+"/reference", reads[0], reads[1], sampleTempFolder+"/"+sampleName+"_alignment", threads=str(settings.threads), bowtie2_args=["--end-to-end", *PILEUP_PAIRS], progress=alignmentProgress)

	if settings.deduplication:

		log("*  *  Marking duplicates....")

		ctx.stage = "marking duplicates"
		runner.run("picard", "AddOrReplaceReadGroups", "I="+sampleTempFolder+"/"+sampleName+"_alignment_sorted.bam", "O="+sampleTempFolder+"/"+sampleName+"_rg_added_sorted.bam", "SO=coordinate", "RGID=id", "RGLB=library", "RGPL=Ilumina", "RGPU=machine", "RGSM=Consensus")
		runner.run("picard", "MarkDuplicates", "I="+sampleTempFolder+"/"+sampleName+"_rg_added_sorted.bam", "O="+sampleTempFolder+"/"+sampleName+"_markedDuplicates.bam", "CREATE_INDEX=true", "VALIDATION_STRINGENCY=SILENT", "M="+sampleTempFolder+"/output.metrics")

	else:
		os.replace(sampleTempFolder+"/"+sampleName+"_alignment_sorted.bam", sampleTempFolder+"/"+sampleName+"_markedDuplicates.bam")
	# lofreq call-parallel needs an index. Only picard made one (CREATE_INDEX), so with deduplication off
	# lofreq failed ("fail to load the index") and, behind os.system, no SNPs were ever called (#82).
	runner.run("samtools", "index", sampleTempFolder+"/"+sampleName+"_markedDuplicates.bam")
	#Analyze snps with lowfreq
	ctx.stage = "SNP calling"
	# faidx writes <fasta>.fai beside the FASTA, and lofreq reads it from there: both get a copy in the
	# temp folder, so nothing is written beside the user's reference, whose folder may be read-only (#155).
	referenceCopy = sampleTempFolder+"/"+os.path.basename(referenceFile)
	shutil.copyfile(referenceFile, referenceCopy)
	runner.run("samtools", "faidx", referenceCopy)

	log("*  Calling SNPs with lofreq")

	runner.run("lofreq", "call-parallel", "--pp-threads", str(settings.threads), *usabledepth.lofreq_options(settings.base_quality), "-f", referenceCopy, "-o", sampleTempFolder+"/"+sampleName+"_SNPs.vcf", sampleTempFolder+"/"+sampleName+"_markedDuplicates.bam")
	restore_reference(sampleTempFolder+"/"+sampleName+"_SNPs.vcf", referenceCopy, referenceFile)

	# Where lofreq had too few reads to find a SNP, an empty or short table isn't an answer (#338).
	ctx.stage = "usable reads"
	depths = usabledepth.count(runner, sampleTempFolder+"/"+sampleName+"_markedDuplicates.bam", settings.base_quality,
	                           sampleTempFolder+"/usable_depth.txt")
	coverage = usabledepth.report(depths, read_genes(settings.annotation_gff), os.path.basename(referenceFile))
	logFile.write("".join(line+"\n" for line in coverage.log))
	for warning in coverage.warnings:
		ctx.warnings.append(warning)
		logFile.write("WARNING: "+warning+"\n")
		log("Warning: "+warning+"\n")

	# Deliver the BAM lofreq called from, with its index, under the name users get (#82). It used to be
	# the pre-marking alignment with deduplication on, and nothing at all with it off (renamed above).
	shutil.move(sampleTempFolder+"/"+sampleName+"_markedDuplicates.bam", os.path.join(outputFolder, sampleName+"_alignment_sorted.bam"))
	shutil.move(sampleTempFolder+"/"+sampleName+"_markedDuplicates.bam"+".bai", os.path.join(outputFolder, sampleName+"_alignment_sorted.bam.bai"))
	remove_files(sampleTempFolder+"/"+sampleName+"_alignment*")
	ctx.stage = "SNP annotation"
	listFiles(sampleTempFolder+"/*SNPs.vcf", sampleTempFolder+"/vcfFilesToExamine")
	runner.run("python3", installationDirectory+"src/scripts/snpCalling/utils/polyAn.py", sampleTempFolder+"/vcfFilesToExamine", referenceFile, settings.annotation_gff)
	listFiles(sampleTempFolder+"/*_snpEffect.txt", sampleTempFolder+"/file2Plot")
	runner.run("python3", installationDirectory+"src/scripts/snpCalling/utils/buildTable.py", sampleTempFolder+"/file2Plot")
	ctx.stage = "outputs"
	for pattern in ("/*_snpEffect.txt", "/*_snpFreq.txt", "/*.vcf"):
		for path in sorted(glob.glob(sampleTempFolder+pattern)):
			shutil.move(path, os.path.join(outputFolder, os.path.basename(path)))
	# The SNP table, named per sample (buildTable.py names every sample's file2Plot_snpTable.txt) (#73).
	# Was `mv <temp>/* ./<outputFolder>/`, which never matched the absolute folder, so the table was
	# deleted with the temp folder. The other temp files are intermediates and go with it.
	shutil.move(sampleTempFolder+"/file2Plot_snpTable.txt", os.path.join(outputFolder, sampleName+"_snpTable.txt"))
	remove_all(sampleTempFolder)


def call_snps_sample(pair, settings, log=print):
	"""Call SNPs for one read pair: its results go to settings.batch_dir. Works in settings.scratch_dir.
	Raises whatever made the sample fail, after closing its files. Gives the caller's working
	directory back either way."""
	ensure_tool_path(settings.installation_directory)
	outputFolder = os.path.abspath(settings.batch_dir)
	os.makedirs(outputFolder, exist_ok=True)
	ctx = batch.SampleContext(os.path.basename(pair[0]))
	here = os.getcwd()
	try:
		os.chdir(settings.scratch_dir)
		_call_snps_sample(pair, ctx, settings, log, outputFolder)
	finally:
		ctx.close()
		os.chdir(here)


def call_snps_one(pair, settings, log=print, on_sample=None):
	"""Call SNPs for one read pair as the batch does, and return its batch.SampleResult (#234): a
	failed sample gets its <sample>_FAILED marker and a log line, and doesn't raise; a completed one
	keeps its warnings. `on_sample(pair)` is called once its name is known. The inputs aren't checked
	here (check_inputs). Works in settings.scratch_dir and gives the caller's working directory back."""
	outputFolder = os.path.abspath(settings.batch_dir)
	os.makedirs(outputFolder, exist_ok=True)
	ctx = batch.SampleContext((pair[0].split("/"))[-1])
	here = os.getcwd()
	try:
		os.chdir(settings.scratch_dir)
		_call_snps_sample(pair, ctx, settings, log, outputFolder, on_sample)
		return batch.record_success(ctx)
	except Exception as exc:   # not KeyboardInterrupt / SystemExit: those still stop the run
		result = batch.record_failure(ctx, exc, traceback.format_exc())
		log("\n\nSample "+ctx.name+" FAILED in stage "+ctx.stage+": "+batch.short_reason(exc)+"\n")
		return result
	finally:
		ctx.close()
		os.chdir(here)


def call_snps_batch(pairs, settings, log=print, on_sample=None):
	"""Call SNPs for every read pair in turn, in the order given; return one batch.SampleResult each
	(ADR-0004 decision 2).

	The inputs are checked first (check_inputs): with any problem, ValueError lists them all and
	nothing runs or is written. A sample that fails gets a <sample>_FAILED marker and an ok=False
	result, and the batch moves on. At the end batch_summary.txt is written to the batch folder.
	`on_sample(pair)` is called as each sample starts, once its name is known and before anything
	else. Works in settings.scratch_dir and gives the caller's working directory back.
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

		results = []
		for dataset in pairs:
			# Every sample starts from the batch's folder, and one failed sample never stops the batch.
			os.chdir(workingDirectory)
			results.append(call_snps_one(dataset, settings, log, on_sample))
		os.chdir(workingDirectory)
		summary = batch.format_summary(results)
		batch.write_summary(outputFolder, results)
		print(summary)
		return results
	finally:
		os.chdir(here)
