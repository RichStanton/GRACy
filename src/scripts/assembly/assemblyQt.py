# -*- coding: utf-8 -*-

# Form implementation generated from reading ui file '../Dropbox/Projects/GRACy/GRACy_UI/assembly.ui'
#
# Created by: PyQt5 UI code generator 5.10.1
#
# WARNING! All changes made in this file will be lost!

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtWidgets import QFileDialog 
from PyQt5.QtWidgets import QInputDialog
from PyQt5.QtWidgets import QMessageBox

import sys,os
import datetime
import time
from Bio import SeqIO

# GRACy's bundled conda bins must be on PATH before any tool runs (issue #33):
# tools are invoked by absolute path, but wrappers such as varscan shell out to a
# bare `java` internally. See src/scripts/utils/toolpath.py.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "utils"))
from toolpath import ensure_tool_path
# #12 / ADR-0004: tools fail loudly; a failed sample doesn't stop the batch.
from toolrunner import ToolRunner, SampleLog, remove_files, remove_all
# Each sample's reads are checked before any tool reads them (#86, ADR-0006).
from fastqcheck import check_pair
# The window scales as a whole on high-DPI displays (#108).
import uiscale
# Each conf is read by key and checked before any sample runs (#15).
import assemblyconf
import qualityfilter
import genomeends
import gapreport
from alignment import bowtie2_index, align_pe
import batch
import shutil
import traceback
import glob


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


class Ui_Form(object):
	def setupUi(self, Form,installationDirectory):
		ensure_tool_path(installationDirectory)
		Form.setObjectName("Form")
		Form.resize(774, 636)
		self.label = QtWidgets.QLabel(Form)
		self.label.setGeometry(QtCore.QRect(20, 20, 321, 20))
		self.label.setObjectName("label")
		self.selectedFilesArea = QtWidgets.QTextEdit(Form)
		self.selectedFilesArea.setGeometry(QtCore.QRect(20, 40, 381, 291))
		self.selectedFilesArea.setObjectName("selectedFilesArea")
		self.inputFileButton = QtWidgets.QPushButton(Form)
		self.inputFileButton.setGeometry(QtCore.QRect(410, 40, 112, 32))
		self.inputFileButton.setObjectName("inputFileButton")
		self.numThreadsCombo = QtWidgets.QComboBox(Form)
		self.numThreadsCombo.setGeometry(QtCore.QRect(560, 40, 81, 28))
		self.numThreadsCombo.setObjectName("numThreadsCombo")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.numThreadsCombo.addItem("")
		self.label_2 = QtWidgets.QLabel(Form)
		self.label_2.setGeometry(QtCore.QRect(560, 20, 201, 20))
		self.label_2.setObjectName("label_2")
		self.label_3 = QtWidgets.QLabel(Form)
		self.label_3.setGeometry(QtCore.QRect(560, 90, 211, 20))
		self.label_3.setObjectName("label_3")
		self.memoryCombo = QtWidgets.QComboBox(Form)
		self.memoryCombo.setGeometry(QtCore.QRect(560, 110, 71, 28))
		self.memoryCombo.setObjectName("memoryCombo")
		self.memoryCombo.addItem("")
		self.memoryCombo.addItem("")
		self.memoryCombo.addItem("")
		self.memoryCombo.addItem("")
		self.memoryCombo.addItem("")
		self.label_4 = QtWidgets.QLabel(Form)
		self.label_4.setGeometry(QtCore.QRect(560, 160, 211, 20))
		self.label_4.setObjectName("label_4")
		self.intermediateFilesCombo = QtWidgets.QComboBox(Form)
		self.intermediateFilesCombo.setGeometry(QtCore.QRect(560, 180, 90, 28))
		self.intermediateFilesCombo.setObjectName("intermediateFilesCombo")
		self.intermediateFilesCombo.addItem("")
		self.intermediateFilesCombo.addItem("")
		self.label_5 = QtWidgets.QLabel(Form)
		self.label_5.setGeometry(QtCore.QRect(30, 360, 76, 20))
		self.label_5.setObjectName("label_5")
		self.logArea = QtWidgets.QTextEdit(Form)
		self.logArea.setGeometry(QtCore.QRect(20, 380, 521, 231))
		self.logArea.setObjectName("logArea")
		self.label_6 = QtWidgets.QLabel(Form)
		self.label_6.setGeometry(QtCore.QRect(560, 380, 191, 191))
		self.label_6.setText("")
		self.label_6.setPixmap(QtGui.QPixmap(installationDirectory+"src/GUI/IconsFinal/Assembly.jpg"))
		self.label_6.setObjectName("label_6")
		self.runButton = QtWidgets.QPushButton(Form)
		self.runButton.setGeometry(QtCore.QRect(560, 580, 191, 32))
		self.runButton.setObjectName("runButton")

		self.retranslateUi(Form)
		QtCore.QMetaObject.connectSlotsByName(Form)

		 #Addition to GUI generated by Qt designer

		self.inputFileButton.clicked.connect(self.selectFiles)
		self.runButton.clicked.connect(self.performAssembly)



	def bowtiePE(self,reference,read1,read2,numTh,runner):
		# Through the command runner (#42), so a failed alignment fails the sample; the shared chain (#13).
		bowtie2_index(runner, installationDirectory, reference, "reference", quiet=True)
		align_pe(runner, "reference", read1, read2, "test", threads=numTh)



	def consensusPortion(self, runner, installationDirectory, start, end, label, vcfName, filteredVcfName):
		"""Consensus on one portion of finalScaffold.fasta, in the current folder (stages 4 and 6, #60):
		extract it, align the clean reads, deduplicate, call variants with varscan, filter, and apply
		them. Leaves <portion>_con.fasta and the two VCFs (renamed to vcfName / filteredVcfName)."""
		reference = portion_reference(start, end)
		self.logArea.append("*  Analyzing "+label+" portion....")
		self.logArea.repaint()
		runner.run("python3", "extractSeqByRange.py", "finalScaffold.fasta", "finalScaffold", start, end, "f")

		self.logArea.append("*  *  Aligning reads to the assembly")
		self.logArea.repaint()
		self.bowtiePE(reference,"../1_cleanReads/qualityFiltered_1.fq","../1_cleanReads/qualityFiltered_2.fq",self.numThreadsCombo.currentText(),runner)

		self.logArea.append("*  *  Extracting mapped reads")
		self.logArea.repaint()
		runner.run("samtools", "view", "-bF", "4", "test_sorted.bam", stdout="mapped.bam")

		self.logArea.append("*  *  Adding group names")
		self.logArea.repaint()
		runner.run("picard", "AddOrReplaceReadGroups", "I=mapped.bam", "O=rg_added_sorted.bam", "SO=coordinate", "RGID=id", "RGLB=library", "RGPL=Ilumina", "RGPU=machine", "RGSM=Consensus")

		self.logArea.append("*  *  Deduplicating")
		self.logArea.repaint()
		runner.run("picard", "MarkDuplicates", "I=rg_added_sorted.bam", "O=dedupped.bam", "CREATE_INDEX=true", "VALIDATION_STRINGENCY=SILENT", "M=output.metrics")

		self.logArea.append("*  *  Calling polymorphisms")
		self.logArea.repaint()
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

		self.logArea.append("*  *  Creating consensus")
		self.logArea.repaint()
		runner.run("bcftools", "consensus", "output_filtered.vcf.gz", stdin=reference, stdout=reference+"_con.fasta")
		shutil.move("output.vcf", vcfName)
		shutil.move("output_filtered.vcf", filteredVcfName)
		remove_files("test*")
		remove_files("*.dict")

	def bwaPE(self,reference,read1,read2,alName,numThreads,editDist,runner):
		# Through the command runner (#44), so a failed alignment fails the sample.
		runner.run("bwa", "index", reference)
		runner.run("bwa", "aln", reference, read1, "-t", numThreads, "-n", editDist, "-k", editDist, stdout="read1.sai")
		runner.run("bwa", "aln", reference, read2, "-t", numThreads, "-n", editDist, "-k", editDist, stdout="read2.sai")
		runner.run("bwa", "sampe", reference, "read1.sai", "read2.sai", read1, read2, stdout=alName+".sam")
		runner.run("python3", installationDirectory+"src/scripts/assembly/utils/cleanSoftAndUnmapped.py", alName+".sam")
		runner.run("samtools", "view", "-bS", alName+".sam_cleaned.sam", stdout=alName+".bam")
		runner.run("samtools", "sort", "-o", alName+"_sorted.bam", alName+".bam")
		runner.run("samtools", "index", alName+"_sorted.bam")

	confFiles = []

	def selectFiles(self):
		filenames, __ = QFileDialog.getOpenFileNames(None,"Select configuration file list","./")
		for filename in filenames:
			self.selectedFilesArea.append((filename.split("/"))[-1])
		self.confFiles = filenames
	
	def refreshTextArea(self,selected):
		self.selectedFilesArea.clear()
		for item in self.confFiles:
			if (item.split("/"))[-1] == selected:
				self.selectedFilesArea.append((item.split("/"))[-1]+"  <---")
			else:
				self.selectedFilesArea.append((item.split("/"))[-1])

	

	def performAssembly(self):
		if str(self.selectedFilesArea.toPlainText()) == "":
			msg = QMessageBox()
			msg.setIcon(QMessageBox.Warning)
			msg.setText("No de novo configuration files has been selected.")
			msg.setWindowTitle("Warning")
			msg.setDetailedText("You should select at least one denovo configuration file\n ")
			msg.setStandardButtons(QMessageBox.Ok)
			msg.exec_()
			return

		# Every conf is checked before any sample runs (#15): a typo is reported now, not after the
		# other samples of an unattended batch have run. Nothing runs until all of them are valid.
		try:
			configs = assemblyconf.load_all(self.confFiles)
		except assemblyconf.ConfigError as exc:
			report = "\n".join(exc.problems)
			print(report)
			self.logArea.append("\nNothing was run: the configuration files have problems.\n" + report + "\n")
			self.logArea.repaint()
			msg = QMessageBox()
			msg.setIcon(QMessageBox.Warning)
			msg.setWindowTitle("Invalid configuration files")
			msg.setText("Nothing was run. Fix these problems in the configuration files:\n\n" + report)
			msg.setStandardButtons(QMessageBox.Ok)
			msg.exec_()
			return

		workingDirectoryList = (self.confFiles[0].split("/"))[:-1]
		workingDirectory = "/".join(workingDirectoryList)

		# One sample per conf file. The body below is the per-sample pipeline; the loop that runs
		# it (after this function) gives each sample its own try/except, so a failure fails that
		# sample and the batch moves on (ADR-0004 decision 2).
		def assembleSample(cFile, config, ctx):
			self.refreshTextArea((cFile.split("/"))[-1])
			projectName = config.project_name
			ctx.name = projectName
			os.makedirs(projectName, exist_ok=True)
			try:
				shutil.copy(cFile, projectName)
			except shutil.SameFileError:
				pass   # the conf already lives in its sample folder
			os.chdir(projectName)
			ctx.sample_dir = os.getcwd()
			remove_files(batch.MARKER_NAME)   # a re-run starts without the old FAILED marker
			logFile = open('logFile.log','w')
			ctx.files.append(logFile)
			ctx.logFile = logFile
			open('tools.log', 'w').close()
			runner = ToolRunner(installationDirectory, log=SampleLog(logFile, os.path.join(ctx.sample_dir, 'tools.log')))
			read1, read2 = config.read1, config.read2
			read1_toFill, read2_toFill = config.read1_to_fill, config.read2_to_fill   # None: not given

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

			#***************************************************************
			#**************** 1 Reads quality filtering ********************
			ctx.stage = "1 (clean reads)"
			#***************************************************************


			logFile.write("Quality filtering: "+("yes" if config.quality_filter else "no"))

			if config.quality_filter:
				
				self.logArea.append("Starting filtering for sample "+projectName)
				self.logArea.repaint()  
				
				
				

				now = datetime.datetime.now()
				logFile.write("Quality filtering started at "+now.strftime("%H:%M"))

				self.logArea.append("*  Running prinseq.....")
				self.logArea.repaint() 
				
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
				
				self.logArea.append("Filtering completed for sample "+projectName+"!!")
				self.logArea.repaint() 
				
				
				

			else:
				
				self.logArea.append("No quality filtering required on project  "+projectName+"")
				self.logArea.repaint() 
				
				
				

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


			#***************************************************************
			#*********************** 2 Denovo assembly *********************
			ctx.stage = "2 (de novo assembly)"
			#***************************************************************
			if config.denovo_assembly:
				
				self.logArea.append("\nPerforming denovo assembly on sample "+projectName+"")
				self.logArea.append("*  Normalizing reads....")
				self.logArea.repaint() 
				
				
				now = datetime.datetime.now()
				logFile.write("De novo assembly started at "+now.strftime("%H:%M"))
				print("\nPerforming denovo assembly.......")
				runner.run("interleave-reads.py", "1_cleanReads/qualityFiltered_1.fq", "1_cleanReads/qualityFiltered_2.fq", "-o", "paired.fq")
				availableMemory = self.memoryCombo.currentText()
				runner.run("normalize-by-median.py", "-k", "17", "-C", "200", "-M", availableMemory+"e9", "-p", "-o", "-", "paired.fq", stdout="paired_normalized.fq")
				runner.run("python3", installationDirectory+"src/scripts/assembly/utils/splitIntervealed.py", "paired_normalized.fq")
				shutil.move("newRead_1.fastq", "./1_cleanReads/"+projectName+"_hq_1.fastq")
				shutil.move("newRead_2.fastq", "./1_cleanReads/"+projectName+"_hq_2.fastq")
				remove_files("paired_normalized.fq", "paired.fq")

				
				self.logArea.append("*  Running SPAdes....")
				self.logArea.repaint() 
				
				
				
				now = datetime.datetime.now()
				runner.run("python3", installationDirectory+"src/scripts/assembly/utils/getBestAssembly.py", "./1_cleanReads/"+projectName+"_hq_1.fastq", "./1_cleanReads/"+projectName+"_hq_2.fastq", "assemblyStatistics.txt", installationDirectory)
				os.makedirs("2_spadesAssembly", exist_ok=True)
				shutil.move("scaffolds.fasta", "./2_spadesAssembly/scaffolds.fasta")
				remove_files("numReads.txt", "subsample_1.fq", "subsample_2.fq", "null", "N50.txt")
				shutil.move("assemblyStatistics.txt", "./2_spadesAssembly/assemblyStatistics.txt")
				
				self.logArea.append("De novo assembly completed on sample "+projectName+"!!")
				self.logArea.append("Normalizing reads....")
				self.logArea.repaint() 
				
				
				


			else:
				
				self.logArea.append("\nNo de novo required for sample "+projectName+"")
				self.logArea.repaint() 
				
				
				
				if os.path.isfile("./2_spadesAssembly/scaffolds.fasta") == False:
					print("You chose not to run assembler but scaffolds.fasta file is not there. Now exiting......")
					logFile.write("ERROR!\n You chose not to run assembler but scaffolds.fasta file is not there\n")
					raise FileNotFoundError("de novo assembly is off but ./2_spadesAssembly/scaffolds.fasta is not there")
			if os.path.isfile("./2_spadesAssembly/scaffolds.fasta") == False:
				print("Something went wrong with the assembly. Now exiting......")
				logFile.write("ERROR!\n Something went wrong with the assembly\n")
				raise RuntimeError("de novo assembly produced no ./2_spadesAssembly/scaffolds.fasta")
			else:
				shutil.rmtree("./2_spadesAssembly/corrected", ignore_errors=True)
				now = datetime.datetime.now()
				logFile.write("De novo assembly ended at "+now.strftime("%H:%M")+"\n\n")



			#***************************************************************
			#******************* 3 Scaffold Orientation ********************
			ctx.stage = "3 (scaffolding)"
			#***************************************************************
			if config.scaffolding:
				now = datetime.datetime.now()
				logFile.write("Scaffolding started at "+now.strftime("%H:%M")+"")
				
				self.logArea.append("\nPerforming scaffodling on sample "+projectName)
				self.logArea.repaint()
				
				
				
				os.makedirs("3_scaffoldsOrientation", exist_ok=True)

				shutil.copy(installationDirectory+"src/scripts/assembly/utils/createCenterScaffold.py", "./3_scaffoldsOrientation/")
				shutil.copy(installationDirectory+"data/merlinReference/merlinGenome_190000_200000_f.txt", "./3_scaffoldsOrientation/")
				shutil.copy(installationDirectory+"src/scripts/assembly/utils/extractSeqByRange.py", "./3_scaffoldsOrientation/")
				shutil.copy(installationDirectory+"src/scripts/assembly/utils/gapPrediction.py", "./3_scaffoldsOrientation/")
				for genomesFile in glob.glob(installationDirectory+"data/merlinReference/hcmv_genomes.fasta*"):
					shutil.copy(genomesFile, "./3_scaffoldsOrientation/")
				#os.system("cp "+installationDirectory+"src/scripts/assembly/utils/cap3 ./3_scaffoldsOrientation/")

				os.chdir("3_scaffoldsOrientation")
				print("Calculating the average insert size......")
				
				self.logArea.append("*  Calculating the average insert size")
				self.logArea.repaint()
				
				
				
				self.bowtiePE("../2_spadesAssembly/scaffolds.fasta","../1_cleanReads/qualityFiltered_1.fq","../1_cleanReads/qualityFiltered_2.fq",self.numThreadsCombo.currentText(),runner)
				runner.run("picard", "CollectInsertSizeMetrics", "I=test_sorted.bam", "O=insert_size_metrics.txt", "H=insert_size_histogram.pdf", "M=0.5")
				# Was `head -8 insert_size_metrics.txt | tail -2 | cut -f 6 | tail -1`: column 6 of line 8.
				with open("insert_size_metrics.txt") as metrics:
					metricLines = metrics.read().split("\n")
				insertSize = metricLines[7].split("\t")[5].rstrip() if len(metricLines) > 7 and len(metricLines[7].split("\t")) > 5 else ""
				if insertSize == "":
					raise RuntimeError("no insert size in insert_size_metrics.txt (picard CollectInsertSizeMetrics)")
				print("insertSize",insertSize)
				
				self.logArea.append("*  Insert size = "+insertSize)
				self.logArea.repaint()
				
				
				

				print("\nAligning the contigs to the merlin reference gneome......")
				
				self.logArea.append("*  Aligning contigs to reference")
				self.logArea.repaint()
				
				
				


				runner.run("python3", "createCenterScaffold.py", projectName, installationDirectory, insertSize, self.numThreadsCombo.currentText())
				shutil.copy("newFinalScaffold.fasta", "longestScaffold.fasta")
				
				self.logArea.append("*  Filling gaps from existing sequences")
				self.logArea.repaint()
				
				
				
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
					
					self.logArea.append("*  Filling gaps with existing sequences")
					self.logArea.repaint()
					
					
					
					gfFile = open("gapfillerlib.txt","w")
					gfFile.write("lib1 bwa ../1_cleanReads/qualityFiltered_1.fq ../1_cleanReads/qualityFiltered_2.fq "+ insertSize+" 0.25 FR")
					gfFile.close()
					runner.run("perl", installationDirectory+"src/scripts/assembly/utils/GapFiller", "-q", installationDirectory, "-l", "gapfillerlib.txt", "-s", "filledGenome.fasta", "-T", self.numThreadsCombo.currentText())
					shutil.move("finalScaffold.fasta", "finalScaffold.fasta_beforeGapfilling")
					shutil.copy("standard_output/standard_output.gapfilled.final.fa", "./finalScaffold.fasta")

				now = datetime.datetime.now()
				
				self.logArea.append("Scaffolding completed on sample "+projectName+"!!")
				self.logArea.repaint()
				
				
				
				logFile.write("Scaffolding finishes at "+now.strftime("%H:%M"))
				if self.intermediateFilesCombo.currentText() == "No":
					remove_all("*.bam", "*.sam", "*.bt2", "*txt", "*ap*", "cent*", "filled*", "hcmv*", "join*", "last*", "long*", "merlin*", "null", "*fastq", "sb*", "sequence*", "standard*", "temp*", "two*", "*.py", "found*", "new*")
				os.chdir("../")
			else:
				
				self.logArea.append("\nNo scaffolding required for sample "+projectName)
				self.logArea.repaint()
				
				
				
				if os.path.isfile("./3_scaffoldsOrientation/finalScaffold.fasta") == False:
					print("You chose not to run the scaffolding step but finalScaffold.fasta file is not there. Now exiting......")
					logFile.write("You chose not to run the scaffolding step but finalScaffold.fasta file is not there. Now exiting......")
					raise FileNotFoundError("scaffolding is off but ./3_scaffoldsOrientation/finalScaffold.fasta is not there")



			#***************************************************************
			#********************** 4 Create Consensus *********************
			ctx.stage = "4 (first consensus)"
			#***************************************************************
			if config.first_consensus:
				now = datetime.datetime.now()
				logFile.write("First consensus calling started at "+now.strftime("%H:%M")+"\n\n")
				
				self.logArea.append("\nFirst round of consensus calling on sample "+projectName)
				self.logArea.repaint()
				
				
				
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
					self.consensusPortion(runner, installationDirectory, *portion)



				finalSequence = ""

				for start, end, _, _, _ in consensus_portions(assemblyLength):
					for seq_record in SeqIO.parse(portion_reference(start, end)+"_con.fasta","fasta"):
						finalSequence+=str(seq_record.seq)

				outfile = open(projectName+"_genome.fasta","w")
				outfile.write(">finalScaffold\n"+finalSequence)
				outfile.close()



				
				self.logArea.append("First round of consensus calling completed on sample "+projectName+"!!")
				self.logArea.repaint()
				
				
				
				now = datetime.datetime.now()
				logFile.write("First consensus calling ended at "+now.strftime("%H:%M")+"\n\n")
				os.chdir("../")
			else:
				if os.path.isfile("./4_createConsensus/"+projectName+"_genome.fasta")==False:
					print("You chose not to run the consensus call step but "+projectName+"_genome.fasta  file is not there. Now exiting......")
					logFile.write("You chose not to run the consensus call step but "+projectName+"_genome.fasta  file is not there. Now exiting......")
					raise FileNotFoundError("first consensus is off but ./4_createConsensus/"+projectName+"_genome.fasta is not there")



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

				
				self.logArea.append("\nRefining assembly on sample "+projectName)
				self.logArea.repaint()
				
				
				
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

					print("Performing Alignment....")
					
					self.logArea.append("*  Aligning reads on assembly")
					self.logArea.repaint()
					
					
					
					self.bwaPE("newReference.fasta",read1,read2,"test",self.numThreadsCombo.currentText(),"0.02",runner) #Change here the number of threads
					runner.run("samtools", "faidx", "newReference.fasta")
					print("Calculating coverage on assembly....")
					
					self.logArea.append("*  Looking for low coverage regions ")
					self.logArea.repaint()
					
					
					
					runner.run("samtools", "mpileup", "-f", "newReference.fasta", "test_sorted.bam", stdout="finalPileup.txt")
					
					self.logArea.append("*  Masking low coverage regions ")
					self.logArea.repaint()
					
					
					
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
					print("Refining the range",line)
					print("Length assembly",len(reference),"From",fields[0],"To",fields[1])

					
					self.logArea.append("*  Filling region "+line+"....")
					self.logArea.repaint()
					
					
					
					edgeTaper = len(line)>2 and gapreport.edge_taper(int(fields[0]), int(fields[1]), len(reference))
					nearEnd = len(line)>2 and gapreport.near_end(int(fields[0]), int(fields[1]), len(reference))
					if edgeTaper:
						# Reads just run out over the genome's first or last few bases: not a gap (#103).
						print("Edge of the genome, not a gap: range",line)
					elif nearEnd:
						# The joiners need a flank on both sides, so this gap is left open, and reported (#103).
						print("Within 3 kb of a genome end, not tried: range",line)
						notRefined.write(gapreport.not_closed_line(fields[0], fields[1], gapreport.NEAR_END))
					elif len(line)>2:
						runner.run("python3", installationDirectory+"src/scripts/assembly/utils/extractSeqByRange.py", "newReference.fasta", "finalScaffold", str(int(fields[0])-1500), str(int(fields[0])-500), "f")
						runner.run("python3", installationDirectory+"src/scripts/assembly/utils/extractSeqByRange.py", "newReference.fasta", "finalScaffold", str(int(fields[1])+500), str(int(fields[1])+1500), "f")

					
						print("Performing joinScaffold_careful algorithm on range",line,"....")
						joiner = "joinScaffolds_careful.py"   # whichever joiner made the joined piece (#102)
						# Joining is best-effort per range: a crash is logged and the existing fallback
						# below handles the missing joined_* file, as before (#44).
						runner.run_best_effort(logFile, "joinScaffolds_careful.py on range "+line, "python3", "joinScaffolds_careful.py", "join", read1_toFill, read2_toFill, "finalScaffold_"+str(int(fields[0])-1500)+"_"+str(int(fields[0])-500)+"_f.txt", "f", "finalScaffold_"+str(int(fields[1])+500)+"_"+str(int(fields[1])+1500)+"_f.txt", "f", installationDirectory, self.numThreadsCombo.currentText())
						if os.path.isfile("joined_finalScaffold_"+str(int(fields[0])-1500)+"_"+str(int(fields[0])-500)+"_f.txt_finalScaffold_"+str(int(fields[1])+500)+"_"+str(int(fields[1])+1500)+"_f.txt")==False:
							print("Refining range",fields[0],fields[1],"with joinScaffold_careful failed. Now trying joinScaffold on range",line,"....")
							joiner = "joinScaffolds.py"
							# Joining is best-effort per range: a crash is logged and the existing fallback
							# below handles the missing joined_* file, as before (#44).
							runner.run_best_effort(logFile, "joinScaffolds.py on range "+line, "python3", "joinScaffolds.py", "join", read1_toFill, read2_toFill, "finalScaffold_"+str(int(fields[0])-1500)+"_"+str(int(fields[0])-500)+"_f.txt", "f", "finalScaffold_"+str(int(fields[1])+500)+"_"+str(int(fields[1])+1500)+"_f.txt", "f", installationDirectory, self.numThreadsCombo.currentText())
							if os.path.isfile("joined_finalScaffold_"+str(int(fields[0])-1500)+"_"+str(int(fields[0])-500)+"_f.txt_finalScaffold_"+str(int(fields[1])+500)+"_"+str(int(fields[1])+1500)+"_f.txt")==False:
								print("Both algorithms failed on range,",line)
								# The gap is left open: record it for logFile.log's warning below (#99).
								notRefined.write(gapreport.not_closed_line(fields[0], fields[1], gapreport.BOTH_FAILED))

							else:
								print("The algorithm joinScaffold was successful on range",line)
								#break
						else:
							print("The algorithm joinScaffold_careful was successful on range",line)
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
									print("Joined piece doesn't fit its flanks, not used on range",line)
									notRefined.write(gapreport.not_closed_line(fields[0], fields[1], misplaced))
							else:
								# The piece isn't used, so the gap is left open: report it (#102).
								print("Joined piece too short ("+str(len(newBit))+" bp), not used on range",line)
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
					print("You chose not to run the assembly refining step but the finalScaffold.fasta file is not there. Now exiting......")
					logFile.write("You chose not to run the assembly refining step but the finalScaffold.fasta file is not there. Now exiting......")
					raise FileNotFoundError("refine assembly is off but its expected output is not there (see logFile.log)")




			#***************************************************************
			#********************** 6 Create Consensus *********************
			ctx.stage = "6 (final consensus)"
			#***************************************************************
			if config.second_consensus:
				now = datetime.datetime.now()
				logFile.write("Second consensus calling started at "+now.strftime("%H:%M")+"\n\n")
				
				self.logArea.append("\nSecond round of consensus calling on sample "+projectName)
				self.logArea.repaint()
				
				
				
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
						self.bowtiePE("newGenome2.fasta","subsample_1.fastq","subsample_2.fastq",self.numThreadsCombo.currentText(),runner)
						runner.run("picard", "CollectInsertSizeMetrics", "I=test_sorted.bam", "O=insert_size_metrics.txt", "H=insert_size_histogram.pdf", "M=0.5")
						# Was `head -8 insert_size_metrics.txt | tail -2 | cut -f 6 | tail -1`: column 6 of line 8.
						with open("insert_size_metrics.txt") as metrics:
							metricLines = metrics.read().split("\n")
						insertSize = metricLines[7].split("\t")[5].rstrip() if len(metricLines) > 7 and len(metricLines[7].split("\t")) > 5 else ""
						if insertSize == "":
							raise RuntimeError("no insert size in insert_size_metrics.txt (picard CollectInsertSizeMetrics)")
						print(insertSize)
						gfFile = open("gapfillerlib.txt","w")
						gfFile.write("lib1 bwa ../1_cleanReads/qualityFiltered_1.fq ../1_cleanReads/qualityFiltered_2.fq "+ insertSize+" 0.25 FR")
						gfFile.close()
						runner.run("perl", installationDirectory+"src/scripts/assembly/utils/GapFiller", "-q", installationDirectory, "-l", "gapfillerlib.txt", "-s", "newGenome2.fasta", "-T", self.numThreadsCombo.currentText())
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
					self.consensusPortion(runner, installationDirectory, *portion)



				finalSequence = ""

				for start, end, _, _, _ in consensus_portions(assemblyLength):
					for seq_record in SeqIO.parse(portion_reference(start, end)+"_con.fasta","fasta"):
						finalSequence+=str(seq_record.seq)

				outfile = open(projectName+"_genome.fasta","w")
				outfile.write(">finalScaffold_"+projectName+"\n"+finalSequence+"\n")
				outfile.close()
				


				self.logArea.append("*  Last consensus calling....")
				self.logArea.repaint()
				
				
				

				self.logArea.append("*  *  Aligning reads to the assembly")
				self.logArea.repaint()
				
				
				
				self.bowtiePE(projectName+"_genome.fasta","../1_cleanReads/qualityFiltered_1.fq","../1_cleanReads/qualityFiltered_2.fq",self.numThreadsCombo.currentText(),runner)
				#self.bwaPE(projectName+"_genome.fasta","../1_cleanReads/qualityFiltered_1.fq","../1_cleanReads/qualityFiltered_2.fq","test",self.numThreadsCombo.currentText(),"0.06")

				self.logArea.append("*  *  Extracting mapped reads")
				self.logArea.repaint()
				
				
				
				runner.run("samtools", "view", "-bF", "4", "test_sorted.bam", stdout="mapped.bam")
				
				self.logArea.append("*  *  Adding group names")
				self.logArea.repaint()
				
				
				
				runner.run("picard", "AddOrReplaceReadGroups", "I=mapped.bam", "O=rg_added_sorted.bam", "SO=coordinate", "RGID=id", "RGLB=library", "RGPL=Ilumina", "RGPU=machine", "RGSM=Consensus")
				
				self.logArea.append("*  *  Deduplicating")
				self.logArea.repaint()
				
				
				
				runner.run("picard", "MarkDuplicates", "I=rg_added_sorted.bam", "O=dedupped.bam", "CREATE_INDEX=true", "VALIDATION_STRINGENCY=SILENT", "M=output.metrics")
				
				self.logArea.append("*  *  Calling polymorphisms")
				self.logArea.repaint()
				
				
				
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
				self.logArea.append("*  *  Creating consensus")
				self.logArea.repaint()
				
				
				
				runner.run("bcftools", "consensus", "output_filtered.vcf.gz", stdin=projectName+"_genome.fasta", stdout=projectName+"_genome.fasta_con.fasta")
				shutil.move("output.vcf", "completeGenome.vcf")
				shutil.move("output_filtered.vcf", "completeGenome_filtered.vcf")
				remove_files("test*")
				remove_files("*.dict")




				
				self.logArea.append("Second round of consensus calling completed on sample "+projectName+"!!\n")
				self.logArea.repaint()
				
				
				shutil.copy(projectName+"_genome.fasta_con.fasta", workingDirectory+"/"+projectName+"_genome.fasta")
				# Is either end of the delivered genome shorter than the reference's (a missing end)?
				# Best effort: reported here, never fails the sample (#116).
				endChecks = genomeends.check_ends(workingDirectory+"/"+projectName+"_genome.fasta", runner)
				endLines = genomeends.warning_lines(endChecks)
				ctx.warnings += genomeends.summary_warnings(endChecks)   # for the batch summary (#123)
				if endLines:
					logFile.write("".join(endLines)+"\n")
				now = datetime.datetime.now()
				logFile.write("Second consensus calling ended at "+now.strftime("%H:%M")+"\n\n")
				os.chdir("../")
			else:
				if os.path.isfile("./6_createConsensus/"+projectName+"_genome.fasta")==False:
					print("You chose not to run the consensus call step but "+projectName+"_genome.fasta  file is not there. Now exiting......")
					logFile.write("You chose not to run the consensus call step but "+projectName+"_genome.fasta  file is not there. Now exiting......")
					raise FileNotFoundError("final consensus is off but ./6_createConsensus/"+projectName+"_genome.fasta is not there")

			
			self.logArea.append("\n\nAll processes completed on sample "+projectName+"!!\n")
			self.logArea.repaint()

		results = []
		for cFile, config in zip(self.confFiles, configs):
			# Every sample starts from the batch folder, wherever a failed one left us (the stages
			# move around with relative chdirs).
			os.chdir(workingDirectory)
			ctx = batch.SampleContext(os.path.basename(cFile))
			try:
				assembleSample(cFile, config, ctx)
				results.append(batch.record_success(ctx))   # with its warnings, if any (#123)
			except Exception as exc:   # not KeyboardInterrupt / SystemExit: those still stop the run
				results.append(batch.record_failure(ctx, exc, traceback.format_exc()))
				self.logArea.append("\n\nSample "+ctx.name+" FAILED in stage "+ctx.stage+": "+batch.short_reason(exc)+"\n")
				self.logArea.repaint()
			finally:
				ctx.close()
		os.chdir(workingDirectory)
		summary = batch.format_summary(results)
		batch.write_summary(workingDirectory, results)
		print(summary)
		msg = QMessageBox()
		msg.setIcon(QMessageBox.Information if batch.all_clean(results) else QMessageBox.Warning)
		msg.setWindowTitle("Assembly finished")
		msg.setText(summary)
		msg.setStandardButtons(QMessageBox.Ok)
		msg.exec_()



	def retranslateUi(self, Form):
		_translate = QtCore.QCoreApplication.translate
		Form.setWindowTitle(_translate("Form", "De novo assembly tool"))
		self.label.setText(_translate("Form", "Configuration files"))
		self.inputFileButton.setText(_translate("Form", "Select files"))
		self.numThreadsCombo.setCurrentText(_translate("Form", "1"))
		self.numThreadsCombo.setItemText(0, _translate("Form", "1"))
		self.numThreadsCombo.setItemText(1, _translate("Form", "2"))
		self.numThreadsCombo.setItemText(2, _translate("Form", "3"))
		self.numThreadsCombo.setItemText(3, _translate("Form", "4"))
		self.numThreadsCombo.setItemText(4, _translate("Form", "5"))
		self.numThreadsCombo.setItemText(5, _translate("Form", "6"))
		self.numThreadsCombo.setItemText(6, _translate("Form", "7"))
		self.numThreadsCombo.setItemText(7, _translate("Form", "8"))
		self.numThreadsCombo.setItemText(8, _translate("Form", "9"))
		self.numThreadsCombo.setItemText(9, _translate("Form", "10"))
		self.numThreadsCombo.setItemText(10, _translate("Form", "11"))
		self.numThreadsCombo.setItemText(11, _translate("Form", "12"))
		self.numThreadsCombo.setItemText(12, _translate("Form", "13"))
		self.numThreadsCombo.setItemText(13, _translate("Form", "14"))
		self.numThreadsCombo.setItemText(14, _translate("Form", "15"))
		self.numThreadsCombo.setItemText(15, _translate("Form", "16"))
		self.numThreadsCombo.setItemText(16, _translate("Form", "17"))
		self.numThreadsCombo.setItemText(17, _translate("Form", "18"))
		self.numThreadsCombo.setItemText(18, _translate("Form", "19"))
		self.numThreadsCombo.setItemText(19, _translate("Form", "20"))
		self.numThreadsCombo.setItemText(20, _translate("Form", "21"))
		self.numThreadsCombo.setItemText(21, _translate("Form", "22"))
		self.numThreadsCombo.setItemText(22, _translate("Form", "23"))
		self.numThreadsCombo.setItemText(23, _translate("Form", "24"))
		self.label_2.setText(_translate("Form", "Number of threads"))
		self.label_3.setText(_translate("Form", "Available memory (Gb)"))
		self.memoryCombo.setItemText(0, _translate("Form", "2"))
		self.memoryCombo.setItemText(1, _translate("Form", "4"))
		self.memoryCombo.setItemText(2, _translate("Form", "8"))
		self.memoryCombo.setItemText(3, _translate("Form", "16"))
		self.memoryCombo.setItemText(4, _translate("Form", "32"))
		self.label_4.setText(_translate("Form", "Leave intermediate files"))
		self.intermediateFilesCombo.setItemText(0, _translate("Form", "No"))
		self.intermediateFilesCombo.setItemText(1, _translate("Form", "Yes"))
		self.label_5.setText(_translate("Form", "Log area"))
		self.runButton.setText(_translate("Form", "Run"))


if __name__ == "__main__":
	import sys
	uiscale.apply_qt_scaling()   # before the QApplication: Qt reads it at start-up (#108)
	app = QtWidgets.QApplication(sys.argv)
	Form = QtWidgets.QWidget()
	installationDirectory = sys.argv[1]
	ui = Ui_Form()
	ui.setupUi(Form,installationDirectory)
	Form.show()
	sys.exit(app.exec_())

