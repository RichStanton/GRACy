"""The assembly pipeline, run without a window (#14, ADR-0007).

`assemble_batch` runs a batch of samples; `assemble_sample` runs one. Both take the checked confs
(`assemblyconf.load_all`, #15) and the **run settings** (`RunSettings`), report progress through a
`log` callable (default `print`), and return `batch.SampleResult`s. The assembly window
(`assemblyQt.py`) is a thin layer over them; the smoke harness and scripts call them directly.
Nothing here imports Qt.

The stages were moved here from the window's `performAssembly` without changing their logic (#14):
each is one function, in order, and they still move between the sample's stage folders with
relative `os.chdir`s. Both public functions give the caller's working directory back.
"""

import datetime
import glob
import os
import shutil
import time
import traceback
from dataclasses import dataclass

from Bio import SeqIO

# GRACy's bundled conda bins must be on PATH before any tool runs (#33). See toolpath.py.
from toolpath import ensure_tool_path
# #12 / ADR-0004: tools fail loudly; a failed sample doesn't stop the batch.
from toolrunner import ToolRunner, SampleLog, remove_files
# Each sample's reads are checked before any tool reads them (#86, ADR-0006).
from fastqcheck import check_pair
import qualityfilter
import genomeends
import intermediates
import gapreport
from alignment import bowtie2_index, align_pe
import batch


@dataclass(frozen=True)
class RunSettings:
	"""The **run settings** of a batch (choices that apply to every sample, never in a `.conf`), plus
	where GRACy is installed and the **batch folder**, where sample folders and batch_summary.txt go."""
	threads: int
	memory_gb: int
	keep_intermediate: bool
	installation_directory: str   # ends with "/": paths are built by concatenation
	batch_dir: str


def consensus_portions(assemblyLength):
	"""The three portions stages 4 and 6 call consensus on, as (start, end, label, VCF name, filtered
	VCF name). The names are inconsistent ("_firstPortion_filtered" but "_filtered_secondPortion") and
	kept exactly: users and later steps read them (#60)."""
	lastStart = str(assemblyLength - 10000)
	return [("1", "15001", "first", "output_firstPortion.vcf", "output_firstPortion_filtered.vcf"),
	        ("15001", lastStart, "second", "output_secondPortion.vcf", "output_filtered_secondPortion.vcf"),
	        (lastStart, "2000000", "third", "output_thirdPortion.vcf", "output_filtered_thirdPortion.vcf")]


def portion_reference(start, end):
	"""The portion's sequence file, as extractSeqByRange.py names it."""
	return "finalScaffold_"+start+"_"+end+"_f.txt"


def bowtiePE(reference,read1,read2,numTh,runner):
	installationDirectory = runner.installation_directory
	# Through the command runner (#42), so a failed alignment fails the sample; the shared chain (#13).
	bowtie2_index(runner, installationDirectory, reference, "reference", quiet=True)
	align_pe(runner, "reference", read1, read2, "test", threads=numTh)

def consensusPortion(runner, installationDirectory, threads, log, start, end, label, vcfName, filteredVcfName):
	"""Consensus on one portion of finalScaffold.fasta, in the current folder (stages 4 and 6, #60):
	extract it, align the clean reads, deduplicate, call variants with varscan, filter, and apply
	them. Leaves <portion>_con.fasta and the two VCFs (renamed to vcfName / filteredVcfName)."""
	reference = portion_reference(start, end)
	log("*  Analyzing "+label+" portion....")
	runner.run("python3", "extractSeqByRange.py", "finalScaffold.fasta", "finalScaffold", start, end, "f")

	log("*  *  Aligning reads to the assembly")
	bowtiePE(reference,"../1_cleanReads/qualityFiltered_1.fq","../1_cleanReads/qualityFiltered_2.fq",threads,runner)

	log("*  *  Extracting mapped reads")
	runner.run("samtools", "view", "-bF", "4", "test_sorted.bam", stdout="mapped.bam")

	log("*  *  Adding group names")
	runner.run("picard", "AddOrReplaceReadGroups", "I=mapped.bam", "O=rg_added_sorted.bam", "SO=coordinate", "RGID=id", "RGLB=library", "RGPL=Ilumina", "RGPU=machine", "RGSM=Consensus")

	log("*  *  Deduplicating")
	runner.run("picard", "MarkDuplicates", "I=rg_added_sorted.bam", "O=dedupped.bam", "CREATE_INDEX=true", "VALIDATION_STRINGENCY=SILENT", "M=output.metrics")

	log("*  *  Calling polymorphisms")
	remove_files("*.dict")   # picard refuses to overwrite an existing .dict
	runner.run("picard", "CreateSequenceDictionary", "R="+reference)
	runner.run("samtools", "faidx", reference)
	runner.run("samtools", "mpileup", "-f", reference, "dedupped.bam", stdout="pileup.txt")
	runner.run("varscan", "mpileup2cns", "pileup.txt", "--variants", "--output-vcf", "1", "--strand-filter", "0", stdout="output.vcf")
	runner.run("python3", installationDirectory+"src/scripts/assembly/utils/varscanFilter.py", "-i", "output.vcf", "-o", "output_filtered.vcf")
	runner.run("perl", installationDirectory+"src/scripts/assembly/utils/vcf-sort", "output_filtered.vcf", stdout="temp.vcf")
	shutil.move("temp.vcf", "output_filtered.vcf")
	runner.run("bgzip", "-c", "output_filtered.vcf", stdout="output_filtered.vcf.gz")
	runner.run("tabix", "-f", "output_filtered.vcf.gz")

	log("*  *  Creating consensus")
	runner.run("bcftools", "consensus", "output_filtered.vcf.gz", stdin=reference, stdout=reference+"_con.fasta")
	shutil.move("output.vcf", vcfName)
	shutil.move("output_filtered.vcf", filteredVcfName)
	remove_files("test*")
	remove_files("*.dict")

def bwaPE(reference,read1,read2,alName,numThreads,editDist,runner):
	installationDirectory = runner.installation_directory
	# Through the command runner (#44), so a failed alignment fails the sample.
	runner.run("bwa", "index", reference)
	runner.run("bwa", "aln", reference, read1, "-t", numThreads, "-n", editDist, "-k", editDist, stdout="read1.sai")
	runner.run("bwa", "aln", reference, read2, "-t", numThreads, "-n", editDist, "-k", editDist, stdout="read2.sai")
	runner.run("bwa", "sampe", reference, "read1.sai", "read2.sai", read1, read2, stdout=alName+".sam")
	runner.run("python3", installationDirectory+"src/scripts/assembly/utils/cleanSoftAndUnmapped.py", alName+".sam")
	runner.run("samtools", "view", "-bS", alName+".sam_cleaned.sam", stdout=alName+".bam")
	runner.run("samtools", "sort", "-o", alName+"_sorted.bam", alName+".bam")
	runner.run("samtools", "index", alName+"_sorted.bam")


def _clean_reads(s):
	config, ctx, log, runner, logFile, projectName, installationDirectory, read1, read2 = s.config, s.ctx, s.log, s.runner, s.logFile, s.projectName, s.installationDirectory, s.read1, s.read2
	#***************************************************************
	#**************** 1 Reads quality filtering ********************
	ctx.stage = "1 (clean reads)"
	#***************************************************************


	logFile.write("Quality filtering: "+("yes" if config.quality_filter else "no"))

	if config.quality_filter:
		
		log("Starting filtering for sample "+projectName)
		
		
		

		now = datetime.datetime.now()
		logFile.write("Quality filtering started at "+now.strftime("%H:%M"))

		log("*  Running prinseq.....")
		
		qualityfilter.quality_filter(config, read1, read2, projectName, runner)
		os.makedirs("1_cleanReads", exist_ok=True)
		testFormat = open(projectName+"_hq_1.fastq")
		header = testFormat.readline().rstrip()
		testFormat.close()
		time.sleep(1)
		if " 1" in header:
			runner.run("python3", installationDirectory+"src/scripts/readsFiltering/utils/changeHeaderFormat.py", projectName+"_hq_1.fastq", projectName+"_hq_2.fastq")
		
		shutil.move(projectName+"_hq_1.fastq", "./1_cleanReads/qualityFiltered_1.fq")
		shutil.move(projectName+"_hq_2.fastq", "./1_cleanReads/qualityFiltered_2.fq")


		now = datetime.datetime.now()
		logFile.write("Quality filtering ended at "+now.strftime("%H:%M")+"\n\n")
		remove_files("badReads1.fastq", "badReads2.fastq", "*filterStats.txt", "*singletons.fastq", "paired_normalized.fq", "paired.fq")
		
		log("Filtering completed for sample "+projectName+"!!")
		
		
		

	else:
		
		log("No quality filtering required on project  "+projectName+"")
		
		
		

		if os.path.isdir("./1_cleanReads/") == True:
			if os.path.isfile("./1_cleanReads/qualityFiltered_1.fq") == False:
				raise FileNotFoundError("quality filtering is off but ./1_cleanReads/qualityFiltered_1.fq does not exist")
			if os.path.isfile("./1_cleanReads/qualityFiltered_2.fq") == False:
				raise FileNotFoundError("quality filtering is off but ./1_cleanReads/qualityFiltered_2.fq does not exist")
		else:
			os.mkdir("1_cleanReads")
			os.chdir("1_cleanReads")
			
		testFormat = open(read1)
		header = testFormat.readline().rstrip()
		testFormat.close()
		time.sleep(1)
		if " 1" in header:
			shutil.copy(read1, "qualityFiltered_1.fq")
			shutil.copy(read2, "qualityFiltered_2.fq")
			runner.run("python3", installationDirectory+"src/scripts/readsFiltering/utils/changeHeaderFormat.py", "qualityFiltered_1.fq", "qualityFiltered_2.fq")
		else:
			# `ln -s` kept an existing link and carried on; keep that behaviour.
			for src, dst in ((read1, "qualityFiltered_1.fq"), (read2, "qualityFiltered_2.fq")):
				if not os.path.lexists(dst):
					os.symlink(src, dst)
			os.chdir("../")


def _denovo_assembly(s):
	config, settings, ctx, log, runner, logFile, projectName, installationDirectory = s.config, s.settings, s.ctx, s.log, s.runner, s.logFile, s.projectName, s.installationDirectory
	#***************************************************************
	#*********************** 2 Denovo assembly *********************
	ctx.stage = "2 (de novo assembly)"
	#***************************************************************
	if config.denovo_assembly:
		
		log("\nPerforming denovo assembly on sample "+projectName+"")
		log("*  Normalizing reads....")
		
		
		now = datetime.datetime.now()
		logFile.write("De novo assembly started at "+now.strftime("%H:%M"))
		log("\nPerforming denovo assembly.......")
		runner.run("interleave-reads.py", "1_cleanReads/qualityFiltered_1.fq", "1_cleanReads/qualityFiltered_2.fq", "-o", "paired.fq")
		availableMemory = str(settings.memory_gb)
		runner.run("normalize-by-median.py", "-k", "17", "-C", "200", "-M", availableMemory+"e9", "-p", "-o", "-", "paired.fq", stdout="paired_normalized.fq")
		runner.run("python3", installationDirectory+"src/scripts/assembly/utils/splitIntervealed.py", "paired_normalized.fq")
		shutil.move("newRead_1.fastq", "./1_cleanReads/"+projectName+"_hq_1.fastq")
		shutil.move("newRead_2.fastq", "./1_cleanReads/"+projectName+"_hq_2.fastq")
		remove_files("paired_normalized.fq", "paired.fq")

		
		log("*  Running SPAdes....")
		
		
		
		now = datetime.datetime.now()
		runner.run("python3", installationDirectory+"src/scripts/assembly/utils/getBestAssembly.py", "./1_cleanReads/"+projectName+"_hq_1.fastq", "./1_cleanReads/"+projectName+"_hq_2.fastq", "assemblyStatistics.txt", installationDirectory)
		os.makedirs("2_spadesAssembly", exist_ok=True)
		shutil.move("scaffolds.fasta", "./2_spadesAssembly/scaffolds.fasta")
		remove_files("numReads.txt", "subsample_1.fq", "subsample_2.fq", "null", "N50.txt")
		shutil.move("assemblyStatistics.txt", "./2_spadesAssembly/assemblyStatistics.txt")
		
		log("De novo assembly completed on sample "+projectName+"!!")
		log("Normalizing reads....")
		
		
		


	else:
		
		log("\nNo de novo required for sample "+projectName+"")
		
		
		
		if os.path.isfile("./2_spadesAssembly/scaffolds.fasta") == False:
			log("You chose not to run assembler but scaffolds.fasta file is not there. Now exiting......")
			logFile.write("ERROR!\n You chose not to run assembler but scaffolds.fasta file is not there\n")
			raise FileNotFoundError("de novo assembly is off but ./2_spadesAssembly/scaffolds.fasta is not there")
	if os.path.isfile("./2_spadesAssembly/scaffolds.fasta") == False:
		log("Something went wrong with the assembly. Now exiting......")
		logFile.write("ERROR!\n Something went wrong with the assembly\n")
		raise RuntimeError("de novo assembly produced no ./2_spadesAssembly/scaffolds.fasta")
	else:
		shutil.rmtree("./2_spadesAssembly/corrected", ignore_errors=True)
		now = datetime.datetime.now()
		logFile.write("De novo assembly ended at "+now.strftime("%H:%M")+"\n\n")


def _scaffold(s):
	config, ctx, log, runner, logFile, projectName, installationDirectory, threads = s.config, s.ctx, s.log, s.runner, s.logFile, s.projectName, s.installationDirectory, s.threads
	#***************************************************************
	#******************* 3 Scaffold Orientation ********************
	ctx.stage = "3 (scaffolding)"
	#***************************************************************
	if config.scaffolding:
		now = datetime.datetime.now()
		logFile.write("Scaffolding started at "+now.strftime("%H:%M")+"")
		
		log("\nPerforming scaffodling on sample "+projectName)
		
		
		
		os.makedirs("3_scaffoldsOrientation", exist_ok=True)

		shutil.copy(installationDirectory+"src/scripts/assembly/utils/createCenterScaffold.py", "./3_scaffoldsOrientation/")
		shutil.copy(installationDirectory+"data/merlinReference/merlinGenome_190000_200000_f.txt", "./3_scaffoldsOrientation/")
		shutil.copy(installationDirectory+"src/scripts/assembly/utils/extractSeqByRange.py", "./3_scaffoldsOrientation/")
		shutil.copy(installationDirectory+"src/scripts/assembly/utils/gapPrediction.py", "./3_scaffoldsOrientation/")
		for genomesFile in glob.glob(installationDirectory+"data/merlinReference/hcmv_genomes.fasta*"):
			shutil.copy(genomesFile, "./3_scaffoldsOrientation/")
		#os.system("cp "+installationDirectory+"src/scripts/assembly/utils/cap3 ./3_scaffoldsOrientation/")

		os.chdir("3_scaffoldsOrientation")
		log("Calculating the average insert size......")
		
		log("*  Calculating the average insert size")
		
		
		
		bowtiePE("../2_spadesAssembly/scaffolds.fasta","../1_cleanReads/qualityFiltered_1.fq","../1_cleanReads/qualityFiltered_2.fq",threads,runner)
		runner.run("picard", "CollectInsertSizeMetrics", "I=test_sorted.bam", "O=insert_size_metrics.txt", "H=insert_size_histogram.pdf", "M=0.5")
		# Was `head -8 insert_size_metrics.txt | tail -2 | cut -f 6 | tail -1`: column 6 of line 8.
		with open("insert_size_metrics.txt") as metrics:
			metricLines = metrics.read().split("\n")
		insertSize = metricLines[7].split("\t")[5].rstrip() if len(metricLines) > 7 and len(metricLines[7].split("\t")) > 5 else ""
		if insertSize == "":
			raise RuntimeError("no insert size in insert_size_metrics.txt (picard CollectInsertSizeMetrics)")
		log("insertSize "+insertSize)
		
		log("*  Insert size = "+insertSize)
		
		
		

		log("\nAligning the contigs to the merlin reference gneome......")
		
		log("*  Aligning contigs to reference")
		
		
		


		runner.run("python3", "createCenterScaffold.py", projectName, installationDirectory, insertSize, threads)
		shutil.copy("newFinalScaffold.fasta", "longestScaffold.fasta")
		
		log("*  Filling gaps from existing sequences")
		
		
		
		runner.run("python3", "gapPrediction.py", "longestScaffold.fasta", "../1_cleanReads/qualityFiltered_1.fq", "../1_cleanReads/qualityFiltered_2.fq", installationDirectory)

		finalScaffoldFile = open("finalScaffold.fasta","w")
		finalScaffoldFile.write(">finalScaffold\n")
		gapPresent = 0
		for seq_record in SeqIO.parse("filledGenome.fasta","fasta"):
			finalScaffoldFile.write(str(seq_record.seq))
			if "N" in str(seq_record.seq):
				gapPresent = 1
		finalScaffoldFile.close()
		if gapPresent == 1:
			
			log("*  Filling gaps with existing sequences")
			
			
			
			gfFile = open("gapfillerlib.txt","w")
			gfFile.write("lib1 bwa ../1_cleanReads/qualityFiltered_1.fq ../1_cleanReads/qualityFiltered_2.fq "+ insertSize+" 0.25 FR")
			gfFile.close()
			runner.run("perl", installationDirectory+"src/scripts/assembly/utils/GapFiller", "-q", installationDirectory, "-l", "gapfillerlib.txt", "-s", "filledGenome.fasta", "-T", threads)
			shutil.move("finalScaffold.fasta", "finalScaffold.fasta_beforeGapfilling")
			shutil.copy("standard_output/standard_output.gapfilled.final.fa", "./finalScaffold.fasta")

		now = datetime.datetime.now()
		
		log("Scaffolding completed on sample "+projectName+"!!")
		
		
		
		logFile.write("Scaffolding finishes at "+now.strftime("%H:%M"))
		os.chdir("../")
	else:
		
		log("\nNo scaffolding required for sample "+projectName)
		
		
		
		if os.path.isfile("./3_scaffoldsOrientation/finalScaffold.fasta") == False:
			log("You chose not to run the scaffolding step but finalScaffold.fasta file is not there. Now exiting......")
			logFile.write("You chose not to run the scaffolding step but finalScaffold.fasta file is not there. Now exiting......")
			raise FileNotFoundError("scaffolding is off but ./3_scaffoldsOrientation/finalScaffold.fasta is not there")


def _first_consensus(s):
	config, ctx, log, runner, logFile, projectName, installationDirectory, threads = s.config, s.ctx, s.log, s.runner, s.logFile, s.projectName, s.installationDirectory, s.threads
	#***************************************************************
	#********************** 4 Create Consensus *********************
	ctx.stage = "4 (first consensus)"
	#***************************************************************
	if config.first_consensus:
		now = datetime.datetime.now()
		logFile.write("First consensus calling started at "+now.strftime("%H:%M")+"\n\n")
		
		log("\nFirst round of consensus calling on sample "+projectName)
		
		
		
		os.makedirs("4_createConsensus", exist_ok=True)
		shutil.copy("./3_scaffoldsOrientation/finalScaffold.fasta", "./4_createConsensus")
		#os.system("cp "+installationDirectory+"assembly/scripts/joinConsensus.py ./4_createConsensus")
		#os.system("cp "+installationDirectory+"assembly/scripts/hcmvConsensusCallPipeline ./4_createConsensus")
		#os.system("cp "+installationDirectory+"assembly/scripts/createConsensus ./4_createConsensus")
		shutil.copy(installationDirectory+"src/scripts/assembly/utils/extractSeqByRange.py", "./4_createConsensus")
		#os.system("cp "+installationDirectory+"assembly/scripts/libdeflate.so ./4_createConsensus")
		os.chdir("4_createConsensus")

		for seq_record in SeqIO.parse("finalScaffold.fasta","fasta"):
			assemblyLength = len(str(seq_record.seq))


		#os.system(installationDirectory+"src/conda/bin/prinseq-lite.pl -fastq ../1_cleanReads/qualityFiltered_1.fq  -fastq2 ../1_cleanReads/qualityFiltered_2.fq -min_qual_mean 25 -trim_qual_right 30 -trim_ns_right 20  -trim_qual_window 5 -trim_qual_step 1 -min_len 80 -out_bad null -out_good ../1_cleanReads/prinSeqReads")
		#os.system(installationDirectory+"/src/conda/bin/python "+installationDirectory+"src/scripts/snpCalling/utils/trimPolyN.py ../1_cleanReads/qualityFiltered_1.fq ../1_cleanReads/qualityFiltered_2.fq")
		# The three portions, each through the same steps (#60; were three copies of them).
		for portion in consensus_portions(assemblyLength):
			consensusPortion(runner, installationDirectory, threads, log, *portion)



		finalSequence = ""

		for start, end, _, _, _ in consensus_portions(assemblyLength):
			for seq_record in SeqIO.parse(portion_reference(start, end)+"_con.fasta","fasta"):
				finalSequence+=str(seq_record.seq)

		outfile = open(projectName+"_genome.fasta","w")
		outfile.write(">finalScaffold\n"+finalSequence)
		outfile.close()



		
		log("First round of consensus calling completed on sample "+projectName+"!!")
		
		
		
		now = datetime.datetime.now()
		logFile.write("First consensus calling ended at "+now.strftime("%H:%M")+"\n\n")
		os.chdir("../")
	else:
		if os.path.isfile("./4_createConsensus/"+projectName+"_genome.fasta")==False:
			log("You chose not to run the consensus call step but "+projectName+"_genome.fasta  file is not there. Now exiting......")
			logFile.write("You chose not to run the consensus call step but "+projectName+"_genome.fasta  file is not there. Now exiting......")
			raise FileNotFoundError("first consensus is off but ./4_createConsensus/"+projectName+"_genome.fasta is not there")


def _refine_assembly(s):
	config, ctx, log, runner, logFile, projectName, installationDirectory, threads, read1, read2, read1_toFill, read2_toFill = s.config, s.ctx, s.log, s.runner, s.logFile, s.projectName, s.installationDirectory, s.threads, s.read1, s.read2, s.read1_toFill, s.read2_toFill
	#***************************************************************
	#********************** 5 Refine Consensus *********************
	ctx.stage = "5 (refine assembly)"
	#***************************************************************
	if config.refine_assembly:
		now = datetime.datetime.now()
		logFile.write("Assembly sequence refining started at "+now.strftime("%H:%M")+"\n\n")

		os.makedirs("5_refineAssembly", exist_ok=True)
		shutil.copy("./4_createConsensus/"+projectName+"_genome.fasta", "./5_refineAssembly/finalScaffold.fasta")
		shutil.copy(installationDirectory+"src/scripts/assembly/utils/joinScaffolds_careful.py", "./5_refineAssembly/")
		shutil.copy(installationDirectory+"src/scripts/assembly/utils/joinScaffolds.py", "./5_refineAssembly/")
		shutil.copy(installationDirectory+"src/scripts/utils/biomodule.py", "./5_refineAssembly/")
		shutil.copy(installationDirectory+"src/scripts/assembly/utils/maskLowCoverage.py", "./5_refineAssembly/")
		shutil.copy(installationDirectory+"src/scripts/assembly/utils/cleanSoftAndUnmapped.py", "./5_refineAssembly/")
		shutil.copy(installationDirectory+"data/merlinReference/sequence_a.fasta", "./5_refineAssembly/")
		shutil.copy(installationDirectory+"src/scripts/assembly/utils/revComp.py", "./5_refineAssembly/")
		os.chdir("5_refineAssembly")




		#Start the refine assembly algorithm

		
		log("\nRefining assembly on sample "+projectName)
		
		
		
		notRefined = open("notRefined.txt","w")


		shutil.copy("finalScaffold.fasta", "newReference.fasta")
		for seq_record in SeqIO.parse("finalScaffold.fasta","fasta"):
					reference = str(seq_record.seq)

		newBits = []
		previousEnd = []
		# Ranges up to 50 bp past the last one picked are skipped (its coordinates shift a
		# little once a gap is closed). Start below -50 so the first pass skips nothing: with
		# 0, a gap starting at 1-50 (e.g. an uncovered start, #103) was never picked.
		previousEnd.append(-51)
		eof = 0
		while True and eof == 0:
			for seq_record in SeqIO.parse("newReference.fasta","fasta"):
					reference = str(seq_record.seq)

			log("Performing Alignment....")
			
			log("*  Aligning reads on assembly")
			
			
			
			bwaPE("newReference.fasta",read1,read2,"test",threads,"0.02",runner) #Change here the number of threads
			runner.run("samtools", "faidx", "newReference.fasta")
			log("Calculating coverage on assembly....")
			
			log("*  Looking for low coverage regions ")
			
			
			
			runner.run("samtools", "mpileup", "-f", "newReference.fasta", "test_sorted.bam", stdout="finalPileup.txt")
			
			log("*  Masking low coverage regions ")
			
			
			
			runner.run("python3", "./maskLowCoverage.py", "newReference.fasta", "finalPileup.txt")
			ranges = open("Nranges_smooth.txt")
			line = ranges.readline().rstrip()
			if not line:
				break
			fields = line.split("\t")

			while int(fields[0]) <= previousEnd[len(previousEnd)-1]+50:
				line = ranges.readline().rstrip()
				if not line:
					eof = 1
					break
				fields = line.split("\t")

			previousEnd.append(int(fields[1]))
			log("Refining the range "+line)
			log("Length assembly "+str(len(reference))+" From "+fields[0]+" To "+fields[1])

			
			log("*  Filling region "+line+"....")
			
			
			
			edgeTaper = len(line)>2 and gapreport.edge_taper(int(fields[0]), int(fields[1]), len(reference))
			nearEnd = len(line)>2 and gapreport.near_end(int(fields[0]), int(fields[1]), len(reference))
			if edgeTaper:
				# Reads just run out over the genome's first or last few bases: not a gap (#103).
				log("Edge of the genome, not a gap: range "+line)
			elif nearEnd:
				# The joiners need a flank on both sides, so this gap is left open, and reported (#103).
				log("Within 3 kb of a genome end, not tried: range "+line)
				notRefined.write(gapreport.not_closed_line(fields[0], fields[1], gapreport.NEAR_END))
			elif len(line)>2:
				runner.run("python3", installationDirectory+"src/scripts/assembly/utils/extractSeqByRange.py", "newReference.fasta", "finalScaffold", str(int(fields[0])-1500), str(int(fields[0])-500), "f")
				runner.run("python3", installationDirectory+"src/scripts/assembly/utils/extractSeqByRange.py", "newReference.fasta", "finalScaffold", str(int(fields[1])+500), str(int(fields[1])+1500), "f")

			
				log("Performing joinScaffold_careful algorithm on range "+line+" ....")
				joiner = "joinScaffolds_careful.py"   # whichever joiner made the joined piece (#102)
				# Joining is best-effort per range: a crash is logged and the existing fallback
				# below handles the missing joined_* file, as before (#44).
				runner.run_best_effort(logFile, "joinScaffolds_careful.py on range "+line, "python3", "joinScaffolds_careful.py", "join", read1_toFill, read2_toFill, "finalScaffold_"+str(int(fields[0])-1500)+"_"+str(int(fields[0])-500)+"_f.txt", "f", "finalScaffold_"+str(int(fields[1])+500)+"_"+str(int(fields[1])+1500)+"_f.txt", "f", installationDirectory, threads)
				if os.path.isfile("joined_finalScaffold_"+str(int(fields[0])-1500)+"_"+str(int(fields[0])-500)+"_f.txt_finalScaffold_"+str(int(fields[1])+500)+"_"+str(int(fields[1])+1500)+"_f.txt")==False:
					log("Refining range "+fields[0]+" "+fields[1]+" with joinScaffold_careful failed. Now trying joinScaffold on range "+line+" ....")
					joiner = "joinScaffolds.py"
					# Joining is best-effort per range: a crash is logged and the existing fallback
					# below handles the missing joined_* file, as before (#44).
					runner.run_best_effort(logFile, "joinScaffolds.py on range "+line, "python3", "joinScaffolds.py", "join", read1_toFill, read2_toFill, "finalScaffold_"+str(int(fields[0])-1500)+"_"+str(int(fields[0])-500)+"_f.txt", "f", "finalScaffold_"+str(int(fields[1])+500)+"_"+str(int(fields[1])+1500)+"_f.txt", "f", installationDirectory, threads)
					if os.path.isfile("joined_finalScaffold_"+str(int(fields[0])-1500)+"_"+str(int(fields[0])-500)+"_f.txt_finalScaffold_"+str(int(fields[1])+500)+"_"+str(int(fields[1])+1500)+"_f.txt")==False:
						log("Both algorithms failed on range, "+line)
						# The gap is left open: record it for logFile.log's warning below (#99).
						notRefined.write(gapreport.not_closed_line(fields[0], fields[1], gapreport.BOTH_FAILED))

					else:
						log("The algorithm joinScaffold was successful on range "+line)
						#break
				else:
					log("The algorithm joinScaffold_careful was successful on range "+line)
					#break


				if os.path.isfile("joined_"+"finalScaffold_"+str(int(fields[0])-1500)+"_"+str(int(fields[0])-500)+"_f.txt_finalScaffold_"+str(int(fields[1])+500)+"_"+str(int(fields[1])+1500)+"_f.txt")==True:
					for seq_record in SeqIO.parse("joined_"+"finalScaffold_"+str(int(fields[0])-1500)+"_"+str(int(fields[0])-500)+"_f.txt_finalScaffold_"+str(int(fields[1])+500)+"_"+str(int(fields[1])+1500)+"_f.txt","fasta"):
						newBit = str(seq_record.seq)
					tooShort = gapreport.too_short_reason(len(newBit), joiner)
					if tooShort is None:
						# Splice it in only if its ends lie in their flanks (#112).
						newReference, misplaced = gapreport.splice(reference, newBit, fields[0], fields[1], joiner)
						if misplaced is None:
							newRef = open("newReference.fasta","w")
							newRef.write(">finalScaffold\n"+newReference)
							newRef.close()
						else:
							# The piece isn't used, so the gap is left open: report it (#112).
							log("Joined piece doesn't fit its flanks, not used on range "+line)
							notRefined.write(gapreport.not_closed_line(fields[0], fields[1], misplaced))
					else:
						# The piece isn't used, so the gap is left open: report it (#102).
						log("Joined piece too short ("+str(len(newBit))+" bp), not used on range "+line)
						notRefined.write(gapreport.not_closed_line(fields[0], fields[1], tooShort))


		notRefined.close()
		noRef = []
		infile2 = open("notRefined.txt")
		while True:
			line = infile2.readline()
			if not line:
				break
			noRef.append(line)
		infile2.close()
		if len(noRef) >0:
			ctx.warnings.append(gapreport.gaps_warning(len(noRef)))   # for the batch summary (#123)
			logFile.write("WARNING! The following ranges were not closed during the assembly refining step:\n")
			for line in noRef:
				logFile.write(line)

		for seq_record in SeqIO.parse("newReference.fasta","fasta"):
			newRefSeq = str(seq_record.seq)
		finalScaffoldFile = open("finalScaffold.fasta","w")
		finalScaffoldFile.write(">finalScaffold\n"+newRefSeq)
		finalScaffoldFile.close()


		now = datetime.datetime.now()
		logFile.write("Assembly sequence refining ended at "+now.strftime("%H:%M"))

		os.chdir("../")

	else:
		if os.path.isfile("./5_refineAssembly/finalScaffold.fasta")==False:
			log("You chose not to run the assembly refining step but the finalScaffold.fasta file is not there. Now exiting......")
			logFile.write("You chose not to run the assembly refining step but the finalScaffold.fasta file is not there. Now exiting......")
			raise FileNotFoundError("refine assembly is off but its expected output is not there (see logFile.log)")


def _final_consensus(s):
	config, ctx, log, runner, logFile, projectName, installationDirectory, threads, batch_dir = s.config, s.ctx, s.log, s.runner, s.logFile, s.projectName, s.installationDirectory, s.threads, s.batch_dir
	#***************************************************************
	#********************** 6 Create Consensus *********************
	ctx.stage = "6 (final consensus)"
	#***************************************************************
	if config.second_consensus:
		now = datetime.datetime.now()
		logFile.write("Second consensus calling started at "+now.strftime("%H:%M")+"\n\n")
		
		log("\nSecond round of consensus calling on sample "+projectName)
		
		
		
		os.makedirs("6_createConsensus", exist_ok=True)
		shutil.copy("5_refineAssembly/finalScaffold.fasta", "./6_createConsensus")
		shutil.copy(installationDirectory+"src/scripts/assembly/utils/extractSeqByRange.py", "./6_createConsensus")
		shutil.copy(installationDirectory+"src/scripts/assembly/utils/revComp.py", "./6_createConsensus/")
		shutil.copy(installationDirectory+"src/scripts/assembly/utils/completeGenome2.py", "./6_createConsensus/")
		shutil.copy(installationDirectory+"src/scripts/utils/biomodule.py", "./6_createConsensus/")
		#os.system("cp "+installationDirectory+"src/scripts/utils/biomodule.py ./6_createConsensus/")


		os.chdir("6_createConsensus")
		#if os.path.isfile("../1_cleanReads/qualityFiltered_1.fq") == False:
	#		os.system(installationDirectory+"src/conda/bin/prinseq-lite.pl -fastq ../1_cleanReads/qualityFiltered_1.fq  -fastq2 ../1_cleanReads/qualityFiltered_2.fq -min_qual_mean 25 -trim_qual_right 30 -trim_ns_right 20  -trim_qual_window 5 -trim_qual_step 1 -min_len 80 -out_bad null -out_good ../1_cleanReads/prinSeqReads")
	#		os.system(installationDirectory+"/src/conda/bin/python "+installationDirectory+"src/scripts/snpCalling/utils/trimPolyN.py ../1_cleanReads/qualityFiltered_1.fq ../1_cleanReads/qualityFiltered_2.fq")

		#Attempts five and three prime ends reconstruction
		runner.run("python3", "completeGenome2.py", installationDirectory, "finalScaffold.fasta", "0")
		if os.path.isfile("newGenome2.fasta") == True:
			for seq_record in SeqIO.parse("newGenome2.fasta","fasta"):
				newGenome2seq = str(seq_record.seq)
				break
			
			if "N" in newGenome2seq:
				# Was `head -40000 reads > subsample` (the first 10,000 reads of each mate).
				for mateReads, subsample in (("../1_cleanReads/qualityFiltered_1.fq", "subsample_1.fastq"), ("../1_cleanReads/qualityFiltered_2.fq", "subsample_2.fastq")):
					with open(mateReads) as fullReads, open(subsample, "w") as subReads:
						for lineNumber, readLine in enumerate(fullReads):
							if lineNumber >= 40000:
								break
							subReads.write(readLine)
				bowtiePE("newGenome2.fasta","subsample_1.fastq","subsample_2.fastq",threads,runner)
				runner.run("picard", "CollectInsertSizeMetrics", "I=test_sorted.bam", "O=insert_size_metrics.txt", "H=insert_size_histogram.pdf", "M=0.5")
				# Was `head -8 insert_size_metrics.txt | tail -2 | cut -f 6 | tail -1`: column 6 of line 8.
				with open("insert_size_metrics.txt") as metrics:
					metricLines = metrics.read().split("\n")
				insertSize = metricLines[7].split("\t")[5].rstrip() if len(metricLines) > 7 and len(metricLines[7].split("\t")) > 5 else ""
				if insertSize == "":
					raise RuntimeError("no insert size in insert_size_metrics.txt (picard CollectInsertSizeMetrics)")
				log(insertSize)
				gfFile = open("gapfillerlib.txt","w")
				gfFile.write("lib1 bwa ../1_cleanReads/qualityFiltered_1.fq ../1_cleanReads/qualityFiltered_2.fq "+ insertSize+" 0.25 FR")
				gfFile.close()
				runner.run("perl", installationDirectory+"src/scripts/assembly/utils/GapFiller", "-q", installationDirectory, "-l", "gapfillerlib.txt", "-s", "newGenome2.fasta", "-T", threads)
				shutil.copy("./standard_output/standard_output.gapfilled.final.fa", "newGenome2.fasta")
				for seq_record in SeqIO.parse("newGenome2.fasta","fasta"):
					newGenome2seq = str(seq_record.seq)
					break
			
			shutil.move("finalScaffold.fasta", "finalScaffold_noEnds.fasta")
			fs = open("finalScaffold.fasta","w")
			fs.write(">finalScaffold\n"+newGenome2seq)
			fs.close()


		for seq_record in SeqIO.parse("finalScaffold.fasta","fasta"):
			assemblyLength = len(str(seq_record.seq))


		
		# The three portions, each through the same steps (#60; were three copies of them).
		for portion in consensus_portions(assemblyLength):
			consensusPortion(runner, installationDirectory, threads, log, *portion)



		finalSequence = ""

		for start, end, _, _, _ in consensus_portions(assemblyLength):
			for seq_record in SeqIO.parse(portion_reference(start, end)+"_con.fasta","fasta"):
				finalSequence+=str(seq_record.seq)

		outfile = open(projectName+"_genome.fasta","w")
		outfile.write(">finalScaffold_"+projectName+"\n"+finalSequence+"\n")
		outfile.close()
		


		log("*  Last consensus calling....")
		
		
		

		log("*  *  Aligning reads to the assembly")
		
		
		
		bowtiePE(projectName+"_genome.fasta","../1_cleanReads/qualityFiltered_1.fq","../1_cleanReads/qualityFiltered_2.fq",threads,runner)
		#bwaPE(projectName+"_genome.fasta","../1_cleanReads/qualityFiltered_1.fq","../1_cleanReads/qualityFiltered_2.fq","test",threads,"0.06")

		log("*  *  Extracting mapped reads")
		
		
		
		runner.run("samtools", "view", "-bF", "4", "test_sorted.bam", stdout="mapped.bam")
		
		log("*  *  Adding group names")
		
		
		
		runner.run("picard", "AddOrReplaceReadGroups", "I=mapped.bam", "O=rg_added_sorted.bam", "SO=coordinate", "RGID=id", "RGLB=library", "RGPL=Ilumina", "RGPU=machine", "RGSM=Consensus")
		
		log("*  *  Deduplicating")
		
		
		
		runner.run("picard", "MarkDuplicates", "I=rg_added_sorted.bam", "O=dedupped.bam", "CREATE_INDEX=true", "VALIDATION_STRINGENCY=SILENT", "M=output.metrics")
		
		log("*  *  Calling polymorphisms")
		
		
		
		remove_files("*.dict")   # picard refuses to overwrite an existing .dict
		runner.run("picard", "CreateSequenceDictionary", "R="+projectName+"_genome.fasta")
		runner.run("samtools", "faidx", projectName+"_genome.fasta")
		runner.run("samtools", "view", "-b", "-h", "-F", "1024", "dedupped.bam", stdout="dedupped_nodup.bam")
		runner.run("bam2fastq", "-o", "deduppedReads#.fastq", "--aligned", "--no-unaligned", "--force", "dedupped_nodup.bam")
		runner.run("samtools", "mpileup", "-f", projectName+"_genome.fasta", "dedupped.bam", stdout="pileup.txt")
		runner.run("varscan", "mpileup2cns", "pileup.txt", "--variants", "--output-vcf", "1", "--strand-filter", "0", stdout="output.vcf")
		runner.run("python3", installationDirectory+"src/scripts/assembly/utils/varscanFilter.py", "-i", "output.vcf", "-o", "output_filtered.vcf", "-1", "deduppedReads_1.fastq", "-g", "1", "-2", "deduppedReads_2.fastq", "-r", projectName+"_genome.fasta", "-p", installationDirectory)
		runner.run("perl", installationDirectory+"src/scripts/assembly/utils/vcf-sort", "output_filtered.vcf", stdout="temp.vcf")
		shutil.move("temp.vcf", "output_filtered.vcf")
		runner.run("bgzip", "-c", "output_filtered.vcf", stdout="output_filtered.vcf.gz")
		runner.run("tabix", "-f", "output_filtered.vcf.gz")
		log("*  *  Creating consensus")
		
		
		
		runner.run("bcftools", "consensus", "output_filtered.vcf.gz", stdin=projectName+"_genome.fasta", stdout=projectName+"_genome.fasta_con.fasta")
		shutil.move("output.vcf", "completeGenome.vcf")
		shutil.move("output_filtered.vcf", "completeGenome_filtered.vcf")
		remove_files("test*")
		remove_files("*.dict")




		
		log("Second round of consensus calling completed on sample "+projectName+"!!\n")
		
		
		shutil.copy(projectName+"_genome.fasta_con.fasta", batch_dir+"/"+projectName+"_genome.fasta")
		ctx.genome = batch_dir+"/"+projectName+"_genome.fasta"   # this run delivered it (#14)
		# Is either end of the delivered genome shorter than the reference's (a missing end)?
		# Best effort: reported here, never fails the sample (#116).
		endChecks = genomeends.check_ends(batch_dir+"/"+projectName+"_genome.fasta", runner)
		endLines = genomeends.warning_lines(endChecks)
		ctx.warnings += genomeends.summary_warnings(endChecks)   # for the batch summary (#123)
		if endLines:
			logFile.write("".join(endLines)+"\n")
		now = datetime.datetime.now()
		logFile.write("Second consensus calling ended at "+now.strftime("%H:%M")+"\n\n")
		os.chdir("../")
	else:
		if os.path.isfile("./6_createConsensus/"+projectName+"_genome.fasta")==False:
			log("You chose not to run the consensus call step but "+projectName+"_genome.fasta  file is not there. Now exiting......")
			logFile.write("You chose not to run the consensus call step but "+projectName+"_genome.fasta  file is not there. Now exiting......")
			raise FileNotFoundError("final consensus is off but ./6_createConsensus/"+projectName+"_genome.fasta is not there")


class _Sample:
	"""What every stage of one sample needs: its conf, the run settings and the open log and runner."""

	def __init__(self, config, settings, ctx, log, runner, logFile):
		self.config = config
		self.settings = settings
		self.ctx = ctx
		self.log = log
		self.runner = runner
		self.logFile = logFile
		self.projectName = config.project_name
		self.installationDirectory = settings.installation_directory
		self.threads = str(settings.threads)
		self.batch_dir = settings.batch_dir
		self.read1, self.read2 = config.read1, config.read2
		self.read1_toFill, self.read2_toFill = config.read1_to_fill, config.read2_to_fill   # None: not given


def _run_sample(config, settings, log, ctx):
	"""One sample, from the batch folder, through every stage; raises if it fails. `ctx` records
	how far it got, for the batch's FAILED marker."""
	os.chdir(settings.batch_dir)
	projectName = config.project_name
	ctx.name = projectName
	os.makedirs(projectName, exist_ok=True)
	try:
		shutil.copy(config.source_path, projectName)
	except shutil.SameFileError:
		pass   # the conf already lives in its sample folder
	os.chdir(projectName)
	ctx.sample_dir = os.getcwd()
	remove_files(batch.MARKER_NAME)   # a re-run starts without the old FAILED marker
	logFile = open('logFile.log','w')
	ctx.files.append(logFile)
	ctx.logFile = logFile
	open('tools.log', 'w').close()
	runner = ToolRunner(settings.installation_directory, log=SampleLog(logFile, os.path.join(ctx.sample_dir, 'tools.log')))
	s = _Sample(config, settings, ctx, log, runner, logFile)
	read1, read2, read1_toFill, read2_toFill = s.read1, s.read2, s.read1_toFill, s.read2_toFill

	now = datetime.datetime.now()
	logFile.write("Date: "+now.strftime("%Y-%m-%d"))
	logFile.write("Sample name: "+projectName)
	logFile.write("Read1 fastq: "+read1)
	logFile.write("Read2 fastq: "+read2+"\n\n\n")

	# Both pairs the conf names, whichever stages are switched on (#86): the reads to assemble,
	# and the reads stage 5 fills gaps with (often the same files; optional with stage 5 off, #15).
	ctx.stage = "input check"
	check_pair(read1, read2)
	if read1_toFill is not None and (read1_toFill, read2_toFill) != (read1, read2):
		check_pair(read1_toFill, read2_toFill)

	_clean_reads(s)
	_denovo_assembly(s)
	_scaffold(s)
	_first_consensus(s)
	_refine_assembly(s)
	_final_consensus(s)

	# The sample completed: with "Leave intermediate files: No" (the default) remove its intermediate
	# files, once, now. A sample that failed never gets here, so it keeps them for diagnosis. Best
	# effort: a file that can't be removed is a warning, not a failure (#129).
	if not settings.keep_intermediate:
		removed, warnings = intermediates.clean_up(ctx.sample_dir, projectName)
		logFile.write(removed)
		ctx.warnings += warnings   # for the batch summary (#123)

	log("\n\nAll processes completed on sample "+projectName+"!!\n")


def assemble_sample(config, settings, log=print):
	"""Assemble one sample; return its batch.SampleResult (warnings, log, the genome it delivered).

	Raises whatever made the sample fail, after closing its log. Gives the caller's working
	directory back either way.
	"""
	ensure_tool_path(settings.installation_directory)
	ctx = batch.SampleContext(os.path.basename(config.source_path or config.project_name))
	here = os.getcwd()
	try:
		_run_sample(config, settings, log, ctx)
		return batch.record_success(ctx)
	finally:
		ctx.close()
		os.chdir(here)


def assemble_batch(configs, settings, log=print, on_sample=None):
	"""Assemble every sample in turn; return one batch.SampleResult each (ADR-0004 decision 2).

	A sample that fails gets a FAILED marker and an ok=False result, and the batch moves on. At the
	end the summary is written to batch_summary.txt in the batch folder and passed to `log`.
	`on_sample(config)` is called as each sample starts. Gives the caller's working directory back.
	"""
	ensure_tool_path(settings.installation_directory)
	here = os.getcwd()
	results = []
	try:
		for config in configs:
			if on_sample is not None:
				on_sample(config)
			ctx = batch.SampleContext(os.path.basename(config.source_path or config.project_name))
			try:
				_run_sample(config, settings, log, ctx)
				results.append(batch.record_success(ctx))   # with its warnings, if any (#123)
			except Exception as exc:   # not KeyboardInterrupt / SystemExit: those still stop the run
				results.append(batch.record_failure(ctx, exc, traceback.format_exc()))
				log("\n\nSample "+ctx.name+" FAILED in stage "+ctx.stage+": "+batch.short_reason(exc)+"\n")
			finally:
				ctx.close()
		batch.write_summary(settings.batch_dir, results)
		log(batch.format_summary(results))
	finally:
		os.chdir(here)
	return results
