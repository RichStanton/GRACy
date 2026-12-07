"""The reads filtering pipeline, run without a window (#133, ADR-0007).

`filter_batch` runs a batch of read pairs; `filter_sample` runs one. They take the pairs (paths of
read 1 and read 2, paired by the caller) and the **run settings** (`RunSettings`), report progress
through a `log` callable (default `print`), and `filter_batch` returns `batch.SampleResult`s. The
reads filtering window (`readsFilteringQt.py`) is a thin layer over them; the smoke harness and
scripts call them directly. Nothing here imports Qt, numpy or matplotlib (the coverage plots import
them when they're drawn).

The pipeline was moved here from the window's `runTool` without changing its logic (#133): the
sample's steps are still one function, and it still works with relative paths in the **scratch
folder**, which it changes into and gives back. Its outputs go to the **batch folder**.
"""

import glob
import os
import shutil
import traceback
from collections import namedtuple
from dataclasses import dataclass

# GRACy's bundled conda bins must be on PATH before any tool runs (#33). See toolpath.py.
from toolpath import ensure_tool_path
# Tools run through the command runner (#46, ADR-0004): a failure raises and fails that sample.
from toolrunner import ToolRunner, SampleLog, remove_files
# Each sample's reads are checked before any tool reads them (#86, ADR-0006).
from fastqcheck import check_pair
from alignment import align_pe
from shellfree import average_depth, count_lines   # were `| awk` and `| wc -l` stages
from percent import format_percent   # summary percentages, rounded to 2 decimals (#75)
from readpairs import get_prefix
import batch


# Length of the HCMV reference genome (bp), used to turn aligned breadth into a
# coverage percentage (#75; was a fraction). Defined once and shared by both coverage calculations (BUG-5,
# issue #6); was previously hardcoded as a magic number at each site.
HCMV_GENOME_SIZE = 235646.0


def filtered_reads_label(hostRemoval, trimming):
	"""What the reads are after the filtering steps that ran, for the summary rows of their Merlin
	alignment (#76): e.g. "reads after host reads removal and adaptor trimming"; None if neither ran
	(the filtered reads would then be the original reads)."""
	steps = [name for name, on in (("host reads removal", hostRemoval), ("adaptor trimming", trimming)) if on]
	return "reads after " + " and ".join(steps) if steps else None


@dataclass(frozen=True)
class RunSettings:
	"""How a batch runs: what the window's widgets set (#133). The pairs are the batch's other input."""
	threads: int
	batch_dir: str              # the batch folder: every sample's outputs ("Output folder"; made absolute)
	host_removal: bool
	name_recoding: bool
	trimming: bool
	deduplication: bool
	merlin_alignment: bool
	installation_directory: str
	scratch_dir: str            # the scratch folder: the pipeline works here, with relative paths
	adapter1: str = ""          # "" (or 5 bases or fewer): trim_galore detects the adapters
	adapter2: str = ""
	bowtie_index: str = ""      # the host index's .rev.1.bt2 file, as chosen; the suffix is stripped
	recoding_file: str = ""     # two tab-separated columns: file name, new file name


# A problem with the inputs, as the window's Warning dialog shows it: its text and detail text.
Problem = namedtuple("Problem", "text detail")


def check_inputs(pairs, settings):
	"""The checks made before a batch runs, in order; returns their problems (none: good to run)."""
	problems = []
	if not pairs:
		problems.append(Problem("No fastq files has been selected.",
		                        "You should select at least one paired end reads dataset.\n "))
	if settings.batch_dir == "":
		problems.append(Problem("An output folder should be selected.",
		                        "You should open the folder where all the produced output files will be saved"))
	if settings.recoding_file == "" and settings.name_recoding:
		problems.append(Problem("A valid recoding table should be provided",
		                        "It seems like you chose to recode the your sequencing data filenames but you did not provide any recoding table file.\n You should select a file reporting two tab separated columns (see manual) "))
	if settings.recoding_file != "" and settings.name_recoding:
		problem = _recoding_table_problem(pairs, settings.recoding_file)
		if problem:
			problems.append(problem)
	dnaBases = "agctAGCT"
	adapter1Chars = settings.adapter1
	adapter2Chars = settings.adapter2
	for base in dnaBases:
		adapter1Chars = adapter1Chars.replace(base,"")
		adapter2Chars = adapter2Chars.replace(base,"")
	if len(adapter1Chars)>0 or len(adapter2Chars) >0:
		problems.append(Problem("One of the adapter contains non-canonical DNA bases",
		                        "Only bases A, G, C and T are allowed in the adapter string "))
	if settings.bowtie_index == "" and settings.host_removal:
		problems.append(Problem("A valid bowtie2 index for the human reference genome should be specified",
		                        "It seems like you chose to remove the human reads but no bowtie2 index for the human reference genome was specified. Please select the file ending with the suffix \"index.1.bt2\" "))
	return problems


def read_recoding_table(path):
	"""The recoding table (#146): two tab-separated columns per line, a file name and the new file name
	its outputs take. Returns (codes, problems): codes maps each first column's basename to its new
	names, in table order, each once; problems are lines without a tab ("line N has no tab: ..."). Blank
	lines are skipped (they used to end the table), as are columns after the second. A table that
	can't be read gives (None, [its error])."""
	try:
		with open(path) as table:
			lines = table.read().split("\n")
	except (OSError, UnicodeDecodeError) as error:
		return None, ["%s: %s" % (path, error)]
	codes, problems = {}, []
	for number, line in enumerate(lines, 1):
		line = line.rstrip()
		if not line:
			continue
		if "\t" not in line:
			problems.append("line %d has no tab: %s" % (number, line))
			continue
		fields = line.split("\t")
		names = codes.setdefault(fields[0].split("/")[-1], [])
		if fields[1] not in names:
			names.append(fields[1])
	return codes, problems


# The recoding table's faults, in the order check_inputs names the first one found (#146).
_TABLE_FAULTS = (
	"The recoding table can't be read",
	"Some lines of the recoding table have no tab",
	"Some selected files aren't in the recoding table",
	"Some new names in the recoding table aren't read 1 names",
	"Two selected samples get the same new name",
	"A selected file is listed twice in the recoding table with different new names",
)


def _recoding_table_problem(pairs, path):
	"""One Problem for everything wrong with the recoding table, or None. Only the rows for the
	selected read-1 files are checked for names, so one table can serve many batches."""
	codes, lines = read_recoding_table(path)
	faults = {0: lines} if codes is None else {1: lines}
	if codes is not None:
		missing, not_read1, twice, samples = [], [], [], {}
		for one, _ in pairs:
			name = one.split("/")[-1]
			new = codes.get(name)
			if not new:
				missing.append("%s: not in the table" % name)
			elif len(new) > 1:
				twice.append("%s: listed as %s" % (name, ", ".join(new)))
			elif get_prefix(new[0]) is None:
				not_read1.append("%s: %s isn't a read 1 name" % (name, new[0]))
			else:
				samples.setdefault(get_prefix(new[0]), []).append(name)
		faults[2] = missing
		faults[3] = not_read1
		faults[4] = ["%s: all become sample %s" % (", ".join(names), sample)
		             for sample, names in sorted(samples.items()) if len(names) > 1]
		faults[5] = twice
	found = [kind for kind in sorted(faults) if faults[kind]]
	if not found:
		return None
	detail = []
	for kind in found:
		detail.append(_TABLE_FAULTS[kind] + ":")
		detail.extend("  " + line for line in faults[kind])
		if kind == 3:
			detail.append("  A new name must end with _1.fastq, _R1_001.fastq, _1.fq or _R1_001.fq.")
	return Problem(_TABLE_FAULTS[found[0]], "%s\n\n%s" % (path, "\n".join(detail)))


def _read_codes(pairs, settings):
	"""File name -> the name its outputs take: from the recoding table (check_inputs has checked
	it), or each file's own name."""
	codes = {}
	if settings.name_recoding == True:
		table, _ = read_recoding_table(settings.recoding_file)
		codes = {name: new[0] for name, new in table.items()}
	else:
		for item in pairs:
			justFile = item[0].split("/")[-1]
			if not justFile in codes:
				codes[justFile] = justFile
			justFile = item[1].split("/")[-1]
			if not justFile in codes:
				codes[justFile] = justFile
	return codes


def _statistics_rows(settings):
	"""The summary table's row names for these settings, and the filtered reads' label (#76)."""
	statisticsToReport = []
	statisticsToReport.append("Original reads")
	filteredReads = None
	numTasks = 1
	if settings.host_removal == True:
		numTasks += 4
		statisticsToReport.append("Number Reads after host reads removal")
		statisticsToReport.append("Percentage Reads after host reads removal")
	if settings.trimming == True:
		numTasks += 2
		statisticsToReport.append("Number Reads after adaptor trimming")
		statisticsToReport.append("Percentage Reads after adaptor trimming")
	if settings.deduplication == True:
		numTasks += 2
		statisticsToReport.append("Number Reads after deduplication")
		statisticsToReport.append("Percentage Reads after deduplication")
	if settings.merlin_alignment == True:
		numTasks += 5
		statisticsToReport.append("Merlin coverage for original reads")
		statisticsToReport.append("Number Original reads mapping to Merlin")
		statisticsToReport.append("Percentage Original reads mapping to Merlin")
		statisticsToReport.append("Number of bases covered by original reads")
		statisticsToReport.append("Percentage of bases covered by original reads")

		# The original reads are aligned before any filtering; the filtered reads get their own rows (#76).
		filteredReads = filtered_reads_label(settings.host_removal, settings.trimming)
		if filteredReads is not None:
			numTasks += 5
			statisticsToReport.append("Merlin coverage for "+filteredReads)
			statisticsToReport.append("Number of "+filteredReads+" mapping to Merlin")
			statisticsToReport.append("Percentage of "+filteredReads+" mapping to Merlin")
			statisticsToReport.append("Number of bases covered by "+filteredReads)
			statisticsToReport.append("Percentage of bases covered by "+filteredReads)

		if settings.deduplication == True:
			numTasks += 5
			statisticsToReport.append("Merlin coverage for deduplicated reads")
			statisticsToReport.append("Number of deduplicated reads mapping to Merlin")
			statisticsToReport.append("Percentage of deduplicated reads mapping to Merlin")
			statisticsToReport.append("Number of bases covered by deduplicated reads")
			statisticsToReport.append("Percentage of bases covered by deduplicated reads")
	return statisticsToReport, filteredReads


def _filter_sample(dataset, ctx, codes, settings, log, datasetStatistics, statisticsToReport, filteredReads, outputFolder):
	"""One sample's steps, in the scratch folder. Appends its summary values to datasetStatistics[dataset]."""
	installationDirectory = settings.installation_directory
	bowtie2Ref = settings.bowtie_index
	if not dataset[0] ==".":
		if not dataset in datasetStatistics:
			datasetStatistics[dataset] = []

		prefix = get_prefix(codes[(dataset[0].split("/"))[-1]])
		# All samples share the output folder, so the FAILED marker is named per sample. The logs are
		# written there directly (they survive a failure); the reads are moved there on success.
		ctx.name = prefix
		ctx.sample_dir = outputFolder
		ctx.marker_name = prefix+"_FAILED"
		remove_files(os.path.join(outputFolder, ctx.marker_name))   # a re-run starts without the old marker
		logFile = open(os.path.join(outputFolder, prefix+"_logFile.txt"), "w")
		ctx.files.append(logFile)
		ctx.logFile = logFile
		toolsLog = os.path.join(outputFolder, prefix+"_tools.log")
		open(toolsLog, "w").close()
		runner = ToolRunner(installationDirectory, log=SampleLog(logFile, toolsLog))
		ctx.stage = "input check"
		check_pair(dataset[0], dataset[1])

		def merlinStatistics(reads1, reads2, plotName, readsNumber, description):
			"""Align a read pair to Merlin and plot its coverage. Returns the five summary values:
			mean depth, reads mapping, % of readsNumber (the pair's own read count, #76), bases
			covered, % of Merlin."""
			log( "Performing alignment for "+description)
			def alignmentProgress(step):
				log( "Done!")
				if step == "view":
					log( "Convert sam to bam....")
				elif step == "sort":
					log( "Sorting bam....")
			# The shared chain (#13); the SAM stays for the mapped-reads count below.
			align_pe(runner, installationDirectory+"data/merlinReference/hcmv", reads1, reads2, "alignment_140875", threads=str(settings.threads), progress=alignmentProgress)
			log( "Calculating coverage for "+description)
			# Was three pipes: `samtools depth -d 10000000 | awk` (mean depth) and `... | wc -l`
			# (breadth) on the same output, now one depth file read in Python (#46).
			runner.run("samtools", "depth", "-d", "10000000", "alignment_140875_sorted.bam", stdout="depth_140875.txt")
			runner.run("samtools", "depth", "-a", "-d", "10000000", "alignment_140875_sorted.bam", stdout="coverage_140875.txt")
			from coverageplot import plot_coverage   # numpy and matplotlib only when a plot is drawn (#133)
			plot_coverage("coverage_140875.txt", plotName)
			avCov = average_depth("depth_140875.txt")
			log( "Done!")
			print("Average coverage for "+description, avCov)
			# Was `samtools view -F 4 | wc -l`: -c counts the same records.
			readsMapping = float(int(runner.run("samtools", "view", "-c", "-F", "4", "alignment_140875.sam")))
			breadthValue = float(count_lines("depth_140875.txt"))
			return [avCov, str(readsMapping), format_percent(readsMapping, readsNumber),
			        str(breadthValue), format_percent(breadthValue, HCMV_GENOME_SIZE)]
		ctx.stage = "copy reads"
		print(dataset)

		log("Starting filtering for reads in dataset "+get_prefix(codes[(dataset[0].split("/"))[-1]]))



		shutil.copyfile(dataset[0], "tempReads_140875_1.fastq")
		shutil.copyfile(dataset[1], "tempReads_140875_2.fastq")
		#Check the format of the input fastq file header
		fqfile = open("tempReads_140875_1.fastq")
		header = fqfile.readline().rstrip()
		if " 1" in header:
			runner.run("python3", installationDirectory+"src/scripts/readsFiltering/utils/changeHeaderFormat.py", "tempReads_140875_1.fastq", "tempReads_140875_2.fastq")


		log( "Calculating the number of reads")

		lineCount = count_lines(dataset[0])   # was `wc -l`



		numberOfReads = lineCount/2
		originalReadsNumber = numberOfReads
		datasetStatistics[dataset].append(numberOfReads)

		log( "Done!\nNumber of reads: "+str(numberOfReads)+"")



		# The original reads' Merlin statistics come from the reads as given, before host removal and
		# trimming replace tempReads_140875_* (#76); they are reported after the filtering rows.
		if settings.merlin_alignment == True:
			ctx.stage = "Merlin alignment (original reads)"
			originalMerlinStatistics = merlinStatistics("tempReads_140875_1.fastq", "tempReads_140875_2.fastq", prefix, originalReadsNumber, "original reads")

		suffixCode = ""
		if settings.host_removal == True:
			suffixCode+="_nh"
			ctx.stage = "host removal"

			log( "Removing human reads from dataset "+get_prefix(codes[(dataset[0].split("/"))[-1]]))

			log( "Mapping reads to the host reference genome....")


			runner.run("bowtie2", "--local", "-x", bowtie2Ref.replace(".rev.1.bt2",""), "-1", "tempReads_140875_1.fastq", "-2", "tempReads_140875_2.fastq", "-p", str(settings.threads), "-S", "hostAlignment_140875.sam")
			#subprocess.call(installationDirectory+"src/conda/bin/bowtie2 --local -x "+bowtie2Ref.replace(".1.bt2","")+" -1 tempReads_140875_1.fastq -2 tempReads_140875_2.fastq -p "+self.numThreadsCombo.currentText()+" -S hostAlignment_140875.sam",shell=True)



			log( "Converting alignment format for reads")


			runner.run("samtools", "view", "-bS", "-h", "hostAlignment_140875.sam", stdout="hostAlignment_140875.bam")

			log( "Done!")





			log( "Extracting unmapped reads")



			runner.run("bam2fastq", "--no-aligned", "--force", "--strict", "-o", "unmapped_140875#.fq", "hostAlignment_140875.bam")



			log( "Done!")



			os.replace("unmapped_140875_1.fq", "tempReads_140875_1.fastq")
			os.replace("unmapped_140875_2.fq", "tempReads_140875_2.fastq")
			remove_files("hostAlignment_140875.bam")


			log( "Calculating the number of host free reads")


			lineCount = count_lines("tempReads_140875_1.fastq")


			numberOfReads = lineCount/2
			datasetStatistics[dataset].append(str(numberOfReads))
			datasetStatistics[dataset].append(format_percent(numberOfReads, originalReadsNumber))

			log( "Done!...... Number of reads: "+str(numberOfReads)+"")






			#step += 1
			#self.progressbar['value']=int( (step/numStep)*100)


		if settings.trimming == True:
			suffixCode += "_tr"


			log( "Trimming reads for dataset "+get_prefix(codes[(dataset[0].split("/"))[-1]]))



			ctx.stage = "trimming"
			print("Performing trim_galore")
			if len(settings.adapter1)>5 and len(settings.adapter2)>5:
				adpt1 = settings.adapter1
				adpt2 = settings.adapter2
				runner.run("trim_galore", "--path_to_cutadapt", installationDirectory+"src/conda/bin/cutadapt", "-paired", "-a", adpt1, "-a2", adpt2, "tempReads_140875_1.fastq", "tempReads_140875_2.fastq")

			else:
				runner.run("trim_galore", "--path_to_cutadapt", installationDirectory+"src/conda/bin/cutadapt", "-paired", "tempReads_140875_1.fastq", "tempReads_140875_2.fastq")




			log( "Done!")




			os.replace("tempReads_140875_1_val_1.fq", "tempReads_140875_1.fastq")
			os.replace("tempReads_140875_2_val_2.fq", "tempReads_140875_2.fastq")
			remove_files("tempReads_140875_1.fastq_trimming_report.txt", "tempReads_140875_2.fastq_trimming_report.txt")


			log( "Calculating the number reads after trimming")


			lineCount = count_lines("tempReads_140875_1.fastq")


			numberOfReads = lineCount/2
			datasetStatistics[dataset].append(str(numberOfReads))
			datasetStatistics[dataset].append(format_percent(numberOfReads, originalReadsNumber))

			log( "Done!...... Number of reads: "+str(numberOfReads)+"")






		filteredReadsNumber = numberOfReads   # after host removal and trimming, whichever ran (#76)

		if settings.deduplication == True:


			log( "Performing deduplication on dataset "+get_prefix(codes[(dataset[0].split("/"))[-1]]))



			ctx.stage = "deduplication"
			with open("dedupTemplate.txt", "w") as fh:
				fh.write("tempReads_140875_1.fastq\ntempReads_140875_2.fastq\n")
			runner.run("fastuniq", "-i", "dedupTemplate.txt", "-t", "q", "-o", get_prefix( codes[ (dataset[0].split("/"))[-1] ] )+suffixCode+"_dd_1.fastq", "-p", get_prefix( codes[ (dataset[0].split("/"))[-1] ]) +suffixCode+"_dd_2.fastq")
			remove_files("dedupTemplate.txt")
			dedupFileName1 = get_prefix( codes[ (dataset[0].split("/"))[-1] ] )+suffixCode+"_dd_1.fastq"
			dedupFileName2 = get_prefix( codes[ (dataset[0].split("/"))[-1] ] )+suffixCode+"_dd_2.fastq"

			log( "Done!")






			log( "Calculating the number reads after deduplicating for dataset "+get_prefix(codes[(dataset[0].split("/"))[-1]]))



			lineCount = count_lines(dedupFileName1)


			numberOfReads = lineCount/2
			dedupReadsNumber = numberOfReads
			datasetStatistics[dataset].append(str(numberOfReads))
			datasetStatistics[dataset].append(format_percent(numberOfReads, originalReadsNumber))

			log( "Done!...... Number of reads: "+str(numberOfReads)+"")





		if settings.merlin_alignment == True:
			datasetStatistics[dataset].extend(originalMerlinStatistics)
			if filteredReads is not None:
				ctx.stage = "Merlin alignment (filtered reads)"
				datasetStatistics[dataset].extend(merlinStatistics("tempReads_140875_1.fastq", "tempReads_140875_2.fastq", prefix+suffixCode, filteredReadsNumber, filteredReads))
			if settings.deduplication == True:
				# The plot is named after the reads it shows (was always "_nh_tr_dd", whatever ran).
				ctx.stage = "Merlin alignment (deduplicated)"
				datasetStatistics[dataset].extend(merlinStatistics(dedupFileName1, dedupFileName2, prefix+suffixCode+"_dd", dedupReadsNumber, "deduplicated reads"))


		ctx.stage = "outputs"
		shutil.move("tempReads_140875_1.fastq", outputFolder+"/"+get_prefix(codes[(dataset[0].split("/"))[-1]])  +suffixCode+"_1.fastq")
		shutil.move("tempReads_140875_2.fastq", outputFolder+"/"+get_prefix(codes[(dataset[0].split("/"))[-1]]) +suffixCode+"_2.fastq")
		if settings.deduplication == True:
			shutil.move(dedupFileName1, os.path.join(outputFolder, dedupFileName1))
			shutil.move(dedupFileName2, os.path.join(outputFolder, dedupFileName2))
		for path in sorted(glob.glob(get_prefix(codes[(dataset[0].split("/"))[-1]])+"*")):   # was `mv <prefix>* <outputFolder>/`
			shutil.move(path, os.path.join(outputFolder, os.path.basename(path)))

		for a in range(len(statisticsToReport)):
			print(statisticsToReport[a],datasetStatistics[dataset][a])

		remove_files("*.sam", "*.bam", "readsMapping", "avCoverage.txt", "breadth.txt")



		for item in datasetStatistics:
			print(item)
			for a in datasetStatistics[item]:
				print(str(a)+"\t")
		print("\n")


def filter_sample(pair, codes, settings, log=print):
	"""Filter one read pair; return its summary values (its column of summaryTable.txt).

	`codes` maps file names to the names the outputs take (filter_batch reads them from the recoding
	table). Works in settings.scratch_dir; its outputs go to settings.batch_dir. Raises whatever made
	the sample fail, after closing its log. Gives the caller's working directory back either way.
	"""
	ensure_tool_path(settings.installation_directory)
	outputFolder = os.path.abspath(settings.batch_dir)
	os.makedirs(outputFolder, exist_ok=True)
	statisticsToReport, filteredReads = _statistics_rows(settings)
	datasetStatistics = {}
	ctx = batch.SampleContext((pair[0].split("/"))[-1])
	here = os.getcwd()
	try:
		os.chdir(settings.scratch_dir)
		_filter_sample(pair, ctx, codes, settings, log, datasetStatistics, statisticsToReport, filteredReads, outputFolder)
		return datasetStatistics[pair]
	finally:
		ctx.close()
		os.chdir(here)


def filter_batch(pairs, settings, log=print, on_sample=None):
	"""Filter every read pair in turn; return one batch.SampleResult each (ADR-0004 decision 2).

	The inputs are checked first (check_inputs): with any problem, ValueError lists them all and
	nothing runs or is written. A sample that fails gets a <prefix>_FAILED marker and an ok=False
	result, and the batch moves on. At the end summaryTable.txt (the completed samples) and
	batch_summary.txt are written to the batch folder. `on_sample(pair)` is called as each sample
	starts. Works in settings.scratch_dir and gives the caller's working directory back.
	"""
	problems = check_inputs(pairs, settings)
	if problems:
		raise ValueError("\n".join(p.text for p in problems))
	ensure_tool_path(settings.installation_directory)
	codes = _read_codes(pairs, settings)

	outputFolder = os.path.abspath(settings.batch_dir)
	os.makedirs(outputFolder, exist_ok=True)
	here = os.getcwd()
	try:
		os.chdir(settings.scratch_dir)
		workingDirectory = os.getcwd()

		#Start filtering

		statisticsToReport, filteredReads = _statistics_rows(settings)
		datasetStatistics = {}

		results = []
		for dataset in pairs:
			if dataset[0] == ".":
				continue
			# Every sample starts from the batch's folder, and one failed sample never stops the batch.
			os.chdir(workingDirectory)
			if on_sample is not None:
				on_sample(dataset)
			ctx = batch.SampleContext((dataset[0].split("/"))[-1])
			try:
				_filter_sample(dataset, ctx, codes, settings, log, datasetStatistics, statisticsToReport, filteredReads, outputFolder)
				results.append(batch.SampleResult(ctx.name, ok=True))
			except Exception as exc:   # not KeyboardInterrupt / SystemExit: those still stop the run
				# A failed sample's partial statistics stay out of summaryTable.txt (the batch summary names it).
				datasetStatistics.pop(dataset, None)
				results.append(batch.record_failure(ctx, exc, traceback.format_exc()))
				log("\n\nSample "+ctx.name+" FAILED in stage "+ctx.stage+": "+batch.short_reason(exc)+"\n")
			finally:
				ctx.close()
		os.chdir(workingDirectory)
		outfile = open("summaryTable.txt","w")
		outfile.write("Statistics\t")


		for item in datasetStatistics:
			outfile.write(get_prefix(codes[(item[0].split("/"))[-1]])  +"\t")
		outfile.write("\n")
		for a in range(len(statisticsToReport)):
			outfile.write(statisticsToReport[a]+"\t")
			for item in datasetStatistics:
				outfile.write(str(datasetStatistics[item][a])+"\t")
			outfile.write("\n")


		outfile.close()
		shutil.move("summaryTable.txt", os.path.join(outputFolder, "summaryTable.txt"))
		remove_files("coverage.txt", "*140875*")
		print("finished")

		log( "\n\nFiltering complete on all datasets!\n")
		summary = batch.format_summary(results)
		batch.write_summary(outputFolder, results)
		print(summary)
		return results
	finally:
		os.chdir(here)
