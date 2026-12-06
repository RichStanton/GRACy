# -*- coding: utf-8 -*-

# Form implementation generated from reading ui file '../Dropbox/Projects/GRACy/GRACy_UI/snpCalling.ui'
#
# Created by: PyQt5 UI code generator 5.10.1
#
# WARNING! All changes made in this file will be lost!

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtWidgets import QFileDialog 
from PyQt5.QtWidgets import QInputDialog
from PyQt5.QtWidgets import QMessageBox
import sys,os

# GRACy's bundled conda bins must be on PATH before any tool runs (issue #33):
# tools are invoked by absolute path, but wrappers such as varscan shell out to a
# bare `java` internally. See src/scripts/utils/toolpath.py.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "utils"))
from toolpath import ensure_tool_path
# The window scales as a whole on high-DPI displays (#108).
import uiscale
# Tools run through the command runner (#48, ADR-0004): a failure raises and fails that sample.
from toolrunner import ToolRunner, SampleLog, remove_files, remove_all
# Each sample's reads are checked before any tool reads them (#86, ADR-0006).
from fastqcheck import check_pair
from alignment import bowtie2_index, align_pe
import batch
import glob
import shutil
import traceback


def listFiles(pattern, dest):
	"""Was `ls PATTERN > DEST`: the matching paths, one per line, sorted."""
	with open(dest, "w") as fh:
		fh.write("".join(path+"\n" for path in sorted(glob.glob(pattern))))


class Ui_Form(object):
	def setupUi(self, Form,installationDirectory):
		ensure_tool_path(installationDirectory)
		Form.setObjectName("Form")
		Form.resize(1222, 580)
		self.label = QtWidgets.QLabel(Form)
		self.label.setGeometry(QtCore.QRect(10, 10, 211, 20))
		self.label.setObjectName("label")
		self.inputFileButton = QtWidgets.QPushButton(Form)
		self.inputFileButton.setGeometry(QtCore.QRect(460, 30, 112, 32))
		self.inputFileButton.setObjectName("inputFileButton")
		self.label_2 = QtWidgets.QLabel(Form)
		self.label_2.setGeometry(QtCore.QRect(600, 80, 191, 20))
		self.label_2.setObjectName("label_2")
		self.cdsFileEntry = QtWidgets.QLineEdit(Form)
		self.cdsFileEntry.setGeometry(QtCore.QRect(600, 100, 241, 32))
		self.cdsFileEntry.setObjectName("cdsFileEntry")
		self.label_3 = QtWidgets.QLabel(Form)
		self.label_3.setGeometry(QtCore.QRect(600, 220, 191, 20))
		self.label_3.setObjectName("label_3")
		self.annotationFileEntry = QtWidgets.QLineEdit(Form)
		self.annotationFileEntry.setGeometry(QtCore.QRect(600, 240, 241, 32))
		self.annotationFileEntry.setObjectName("annotationFileEntry")
		self.cdsFileButton = QtWidgets.QPushButton(Form)
		self.cdsFileButton.setGeometry(QtCore.QRect(850, 100, 112, 32))
		self.cdsFileButton.setObjectName("cdsFileButton")
		self.annotationFileButton = QtWidgets.QPushButton(Form)
		self.annotationFileButton.setGeometry(QtCore.QRect(850, 240, 112, 32))
		self.annotationFileButton.setObjectName("annotationFileButton")
		self.label_4 = QtWidgets.QLabel(Form)
		self.label_4.setGeometry(QtCore.QRect(600, 150, 191, 20))
		self.label_4.setObjectName("label_4")
		self.genomeFileEntry = QtWidgets.QLineEdit(Form)
		self.genomeFileEntry.setGeometry(QtCore.QRect(600, 170, 241, 32))
		self.genomeFileEntry.setObjectName("genomeFileEntry")
		self.label_5 = QtWidgets.QLabel(Form)
		self.label_5.setGeometry(QtCore.QRect(600, 10, 191, 20))
		self.label_5.setObjectName("label_5")
		self.genomeFileButton = QtWidgets.QPushButton(Form)
		self.genomeFileButton.setGeometry(QtCore.QRect(850, 170, 112, 32))
		self.genomeFileButton.setObjectName("genomeFileButton")
		self.outputFolderEntry = QtWidgets.QLineEdit(Form)
		self.outputFolderEntry.setGeometry(QtCore.QRect(600, 30, 241, 32))
		self.outputFolderEntry.setObjectName("outputFolderEntry")
		self.outputFolderButton = QtWidgets.QPushButton(Form)
		self.outputFolderButton.setGeometry(QtCore.QRect(850, 30, 112, 32))
		self.outputFolderButton.setObjectName("outputFolderButton")
		self.label_6 = QtWidgets.QLabel(Form)
		self.label_6.setGeometry(QtCore.QRect(1050, 10, 191, 20))
		self.label_6.setObjectName("label_6")
		self.numThreadsCombo = QtWidgets.QComboBox(Form)
		self.numThreadsCombo.setGeometry(QtCore.QRect(1110, 30, 90, 28))
		self.numThreadsCombo.setLayoutDirection(QtCore.Qt.LeftToRight)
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
		self.label_7 = QtWidgets.QLabel(Form)
		self.label_7.setGeometry(QtCore.QRect(1050, 80, 191, 20))
		self.label_7.setObjectName("label_7")
		self.baseQualityCombo = QtWidgets.QComboBox(Form)
		self.baseQualityCombo.setGeometry(QtCore.QRect(1110, 100, 90, 28))
		self.baseQualityCombo.setObjectName("baseQualityCombo")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.baseQualityCombo.addItem("")
		self.label_8 = QtWidgets.QLabel(Form)
		self.label_8.setGeometry(QtCore.QRect(10, 300, 191, 20))
		self.label_8.setObjectName("label_8")
		self.label_9 = QtWidgets.QLabel(Form)
		self.label_9.setGeometry(QtCore.QRect(1000, 320, 201, 211))
		self.label_9.setText("")
		self.label_9.setPixmap(QtGui.QPixmap(installationDirectory+"src/GUI/IconsFinal/SNPcalling.jpg"))
		self.label_9.setObjectName("label_9")
		self.logArea = QtWidgets.QTextEdit(Form)
		self.logArea.setGeometry(QtCore.QRect(10, 320, 981, 241))
		self.logArea.setObjectName("logArea")
		self.runButton = QtWidgets.QPushButton(Form)
		self.runButton.setGeometry(QtCore.QRect(1000, 530, 201, 32))
		self.runButton.setObjectName("runButton")
		self.deduplicationCombo = QtWidgets.QComboBox(Form)
		self.deduplicationCombo.setGeometry(QtCore.QRect(1110, 170, 90, 28))
		self.deduplicationCombo.setObjectName("deduplicationCombo")
		self.deduplicationCombo.addItem("")
		self.deduplicationCombo.addItem("")
		self.label_10 = QtWidgets.QLabel(Form)
		self.label_10.setGeometry(QtCore.QRect(1020, 150, 191, 20))
		self.label_10.setObjectName("label_10")
		self.selectedFilesArea = QtWidgets.QTextEdit(Form)
		self.selectedFilesArea.setGeometry(QtCore.QRect(10, 30, 441, 251))
		self.selectedFilesArea.setObjectName("selectedFilesArea")

		self.retranslateUi(Form)
		QtCore.QMetaObject.connectSlotsByName(Form)

		#Addition to GUI generated by Qt designer

		self.inputFileButton.clicked.connect(self.selectFiles)
		self.cdsFileButton.clicked.connect(self.selectCDSfile)
		self.annotationFileButton.clicked.connect(self.selectAnnotationFile)
		self.genomeFileButton.clicked.connect(self.selectGenomeFile)
		self.outputFolderButton.clicked.connect(self.selectOuputFolder)
		self.runButton.clicked.connect(self.runTool)


	onlyfiles = []
	def selectFiles(self):
		self.selectedFilesArea.clear()
		self.onlyfiles = []
		filenames,__ = QFileDialog.getOpenFileNames(None, "Select paired end fastq files","./","*.fastq *.fq")
		if len(filenames)>0:
			for a in filenames:
				if "_1.fastq" in a:
					self.selectedFilesArea.append((a.replace("_1.fastq","").split("/")[-1]))
				if "R1_001.fastq" in a:
					self.selectedFilesArea.append((a.replace("_R1_001.fastq","").split("/"))[-1])
				if "_1.fq" in a:
					self.selectedFilesArea.append((a.replace("_1.fq","").split("/"))[-1])
				if "R1_001.fq" in a:
					self.selectedFilesArea.append((a.replace("_R1_001.fq","").split("/"))[-1])

		for a in range(0,len(filenames)-1,+2):
			if ("_1.fastq" in filenames[a] or "_2.fastq" in filenames[a] or "_R1_001.fastq" in filenames[a] or "_R2_001.fastq" in filenames[a] or "_1.fq" in filenames[a] or "_2.fq" in filenames[a] or "_R1_001.fq" in filenames[a] or "_R2_001.fq" in filenames[a])  and ( "_1.fastq" in filenames[a+1] or "_2.fastq" in filenames[a+1] or "_R1_001.fastq" in filenames[a+1] or "_R2_001.fastq" in filenames[a+1] or "_1.fq" in filenames[a+1] or "_2.fq" in filenames[a+1] or "_R1_001.fq" in filenames[a+1] or "_R2_001.fq" in filenames[a+1]):
				self.onlyfiles.append((filenames[a],filenames[a+1]))
			else:
				msg = QMessageBox()
				msg.setIcon(QMessageBox.Warning)
				msg.setText("Some of the selected files are not in the expected format")
				msg.setWindowTitle("Warning")
				msg.setDetailedText("Accepted format are _1.fastq   _2.fastq\n_1.fq   _2.fastq\n_R1_001.fastq   _R2_001.fastq\n_R1_001.fq   _R2_001.fq\n ")
				msg.setStandardButtons(QMessageBox.Ok)
				msg.exec_()

	def refreshTextArea(self,selected):
		self.selectedFilesArea.clear()
		for item in self.onlyfiles:
			if "_1.fastq" in item[0]:

				if (item[0].replace("_1.fastq","").split("/"))[-1] == selected:
					self.selectedFilesArea.append((item[0].replace("_1.fastq","").split("/")[-1])+"  <--- ")
				else:
					self.selectedFilesArea.append((item[0].replace("_1.fastq","").split("/")[-1]))
			if "R1_001.fastq" in item[0]:
				if (item[0].replace("_R1_001.fastq","").split("/"))[-1] == selected:
					self.selectedFilesArea.append((item[0].replace("_R1_001.fastq","").split("/"))[-1]+"  <---")
				else:
					self.selectedFilesArea.append((item[0].replace("_R1_001.fastq","").split("/"))[-1])
			if "_1.fq" in item[0]:
				if (item[0].replace("_1.fq","").split("/"))[-1] == selected:
					self.selectedFilesArea.append((item[0].replace("_1.fq","").split("/"))[-1]+"  <---")
				else:
					self.selectedFilesArea.append((item[0].replace("_1.fq","").split("/"))[-1])
			if "R1_001.fq" in item[0]:
				if (item[0].replace("_R1_001.fq","").split("/"))[-1] == selected:
					self.selectedFilesArea.append((item[0].replace("_R1_001.fq","").split("/"))[-1]+"  <---")
				else:
					self.selectedFilesArea.append((item[0].replace("_R1_001.fq","").split("/"))[-1])
			
		
		


	def getPrefix(self,a):
		if "_1.fastq" in a:
			return ((a.replace("_1.fastq","").split("/")[-1]))
		if "R1_001.fastq" in a:
			return ((a.replace("_R1_001.fastq","").split("/"))[-1])
		if "_1.fq" in a:
			return ((a.replace("_1.fq","").split("/"))[-1])
		if "R1_001.fq" in a:
			return ((a.replace("_R1_001.fq","").split("/"))[-1])

	
	def selectCDSfile(self):
		filename,__ = QFileDialog.getOpenFileName(None,"Select CDS file","./","*.fasta *.fas *.fa")
		self.cdsFileEntry.setText(filename) 

	def selectAnnotationFile(self):
		filename, __= QFileDialog.getOpenFileName(None,"Select annotation file","./","*.gff *.gff3")
		self.annotationFileEntry.setText(filename)
	
	def selectGenomeFile(self):
		filename, __= QFileDialog.getOpenFileName(None,"Select Genome fasta file","./","*.fasta *.fas *.fa")
		self.genomeFileEntry.setText(filename)

	def selectOuputFolder(self):
		foldername = QFileDialog.getExistingDirectory(None,"Select output folder","./")
		self.outputFolderEntry.setText(foldername)

	def runTool(self):
		outputFolder = self.outputFolderEntry.text()
		if outputFolder == "No folder selected":
			msg = QMessageBox()
			msg.setIcon(QMessageBox.Warning)
			msg.setText("An output folder should be selected.")
			msg.setWindowTitle("Warning")
			msg.setDetailedText("You should open the folder where all the produced output files will be saved")
			msg.setStandardButtons(QMessageBox.Ok)
			msg.exec_()
			return

		if str(self.selectedFilesArea.toPlainText()) == "":
			msg = QMessageBox()
			msg.setIcon(QMessageBox.Warning)
			msg.setText("No fastq files has been selected.")
			msg.setWindowTitle("Warning")
			msg.setDetailedText("You should select at least one paired end reads dataset.\n ")
			msg.setStandardButtons(QMessageBox.Ok)
			msg.exec_()
			return

		referenceFile = self.genomeFileEntry.text()
		if referenceFile == "":
			msg = QMessageBox()
			msg.setIcon(QMessageBox.Warning)
			msg.setText("A reference genome should be provided")
			msg.setWindowTitle("Warning")
			msg.setDetailedText("You should open the fasta formatted sequence file of the genome you are working on")
			msg.setStandardButtons(QMessageBox.Ok)
			msg.exec_()
			return

		gffFile = self.annotationFileEntry.text()
		if gffFile == "":
			msg = QMessageBox()
			msg.setIcon(QMessageBox.Warning)
			msg.setText("An annotation file should be provided")
			msg.setWindowTitle("Warning")
			msg.setDetailedText("You should open the gff formatted annotation file of the genome you are working on")
			msg.setStandardButtons(QMessageBox.Ok)
			msg.exec_()
			return

		cdsFile = self.cdsFileEntry.text()
		if cdsFile == "":
			msg = QMessageBox()
			msg.setIcon(QMessageBox.Warning)
			msg.setText("A CDS file should be provided")
			msg.setWindowTitle("Warning")
			msg.setDetailedText("You should open the fasta formatted coding sequence file of the genome you are working on")
			msg.setStandardButtons(QMessageBox.Ok)
			msg.exec_()
			return

		outputFolder = os.path.abspath(outputFolder)
		os.makedirs(outputFolder, exist_ok=True)
		workingDirectory = os.getcwd()
			
		

				

		def processSample(dataset, ctx):
			read1 = dataset[0]
			read2 = dataset[1]
			sampleName = self.getPrefix((dataset[0].split("/"))[-1])
			self.refreshTextArea(sampleName)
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
			

			sampleTempFolder = sampleName+"_4864985345_tempFolder"
			os.makedirs(sampleTempFolder, exist_ok=True)
			ctx.stage = "reference index"
			bowtie2_index(runner, installationDirectory, referenceFile, "./"+sampleTempFolder+"/reference", quiet=True)

			print("Analising sample",sampleName)
			
			self.logArea.append("Analising sample"+sampleName+"....")
			self.logArea.repaint()
			
			
			


			
			self.logArea.append("*  Reads quality filtering before alignment")
			self.logArea.repaint()
			
			
			

			
			self.logArea.append("*  *  Running Trimgalore....")
			self.logArea.repaint()
			
			
			



			print("Reads quality filtering before alignment")
			print("Running Trimgalore")
			if ".fastq" in read1:
				prefix1 = ((read1.split("/"))[-1]).replace(".fastq","")
				prefix2 = ((read2.split("/"))[-1]).replace(".fastq","")
			if ".fq" in read1:
				prefix1 = ((read1.split("/"))[-1]).replace(".fq","")
				prefix2 = ((read2.split("/"))[-1]).replace(".fq","")

			ctx.stage = "quality filtering"
			runner.run("trim_galore", "--path_to_cutadapt", installationDirectory+"src/conda/bin/cutadapt", "--paired", "-q", "0", read1, read2, "-o", sampleTempFolder)

			
			self.logArea.append("*  *  Performing deduplication....")
			self.logArea.repaint()
			
			
			


			print("Performing deduplication")
			ctx.stage = "deduplication"
			with open(sampleTempFolder+"/inputFastUniq", "w") as fh:
				fh.write(sampleTempFolder+"/"+prefix1+"_val_1.fq\n"+sampleTempFolder+"/"+prefix2+"_val_2.fq\n")
			runner.run("fastuniq", "-i", sampleTempFolder+"/inputFastUniq", "-t", "q", "-o", sampleTempFolder+"/"+sampleName+"_trimmed_dedup_1.fastq", "-p", sampleTempFolder+"/"+sampleName+"_trimmed_dedup_2.fastq")

			print("Performing prinseq quality filtering")

			
			self.logArea.append("*  Running Prinseq....")
			self.logArea.repaint()
			
			
			
			ctx.stage = "quality filtering (prinseq)"
			runner.run("prinseq-lite.pl", "-fastq", sampleTempFolder+"/"+sampleName+"_trimmed_dedup_1.fastq", "-fastq2", sampleTempFolder+"/"+sampleName+"_trimmed_dedup_2.fastq", "-min_qual_mean", "25", "-trim_qual_right", "30", "-trim_ns_right", "20", "-trim_qual_window", "5", "-trim_qual_step", "1", "-min_len", "80", "-out_bad", "null", "-out_good", sampleName+"_trimmed_dedup_pr")
			for path in sorted(glob.glob(sampleName+"_trimmed_dedup_pr*")):   # was `mv <sample>_trimmed_dedup_pr* ./<temp>`
				shutil.move(path, os.path.join(sampleTempFolder, os.path.basename(path)))
			runner.run("python3", installationDirectory+"src/scripts/snpCalling/utils/trimPolyN.py", sampleTempFolder+"/"+sampleName+"_trimmed_dedup_pr_1.fastq", sampleTempFolder+"/"+sampleName+"_trimmed_dedup_pr_2.fastq")

			
			self.logArea.append("*  Reads alignment on reference")
			self.logArea.repaint()
			
			
			

			
			self.logArea.append("*  *  Performing alignment....")
			self.logArea.repaint()
			
			
			

			print("Aigning reads to reference")
			ctx.stage = "alignment"
			def alignmentProgress(step):
				if step == "view":
					self.logArea.append("*  *  Converting sam to bam....")
					self.logArea.repaint()
					print("Converting sam to bam")
				elif step == "sort":
					self.logArea.append("*  *  Sorting bam....")
					self.logArea.repaint()
					print("Sorting bam")
			# The shared chain (#13): bowtie2 -> sam -> bam -> sorted bam, as before.
			align_pe(runner, sampleTempFolder+"/reference", sampleTempFolder+"/"+sampleName+"_trimmed_dedup_pr_1.fastq", sampleTempFolder+"/"+sampleName+"_trimmed_dedup_pr_2.fastq", sampleTempFolder+"/"+sampleName+"_alignment", threads=self.numThreadsCombo.currentText(), bowtie2_args=["--end-to-end"], progress=alignmentProgress)

			if self.deduplicationCombo.currentText()=="Yes":
				
				self.logArea.append("*  *  Marking duplicates....")
				self.logArea.repaint()
				
				
				

				print("Marking duplicates ")
				ctx.stage = "marking duplicates"
				runner.run("picard", "AddOrReplaceReadGroups", "I="+sampleTempFolder+"/"+sampleName+"_alignment_sorted.bam", "O="+sampleTempFolder+"/"+sampleName+"_rg_added_sorted.bam", "SO=coordinate", "RGID=id", "RGLB=library", "RGPL=Ilumina", "RGPU=machine", "RGSM=Consensus")
				runner.run("picard", "MarkDuplicates", "I="+sampleTempFolder+"/"+sampleName+"_rg_added_sorted.bam", "O="+sampleTempFolder+"/"+sampleName+"_markedDuplicates.bam", "CREATE_INDEX=true", "VALIDATION_STRINGENCY=SILENT", "M="+sampleTempFolder+"/output.metrics")

			else:
				os.replace(sampleTempFolder+"/"+sampleName+"_alignment_sorted.bam", sampleTempFolder+"/"+sampleName+"_markedDuplicates.bam")
			# lofreq call-parallel needs an index. Only picard made one (CREATE_INDEX), so with deduplication off
			# lofreq failed ("fail to load the index") and, behind os.system, no SNPs were ever called (#82).
			runner.run("samtools", "index", sampleTempFolder+"/"+sampleName+"_markedDuplicates.bam")
			print("Calling snps with lofreq")
			#Analyze snps with lowfreq
			ctx.stage = "SNP calling"
			runner.run("samtools", "faidx", referenceFile)
			
			self.logArea.append("*  Calling SNPs with lofreq")
			self.logArea.repaint()
			
			
			

			runner.run("lofreq", "call-parallel", "--pp-threads", self.numThreadsCombo.currentText(), "-q", str(self.baseQualityCombo.currentText()), "-Q", str(self.baseQualityCombo.currentText()), "-f", referenceFile, "-o", sampleTempFolder+"/"+sampleName+"_SNPs.vcf", sampleTempFolder+"/"+sampleName+"_markedDuplicates.bam")
			print("Lofreq terminated")
			#sys.stdin.read(1)

			#Analyze indes using the GATK pipeline

			


			runner.run("samtools", "faidx", referenceFile)




			# Deliver the BAM lofreq called from, with its index, under the name users get (#82). It used to be
			# the pre-marking alignment with deduplication on, and nothing at all with it off (renamed above).
			shutil.move(sampleTempFolder+"/"+sampleName+"_markedDuplicates.bam", os.path.join(outputFolder, sampleName+"_alignment_sorted.bam"))
			shutil.move(sampleTempFolder+"/"+sampleName+"_markedDuplicates.bam"+".bai", os.path.join(outputFolder, sampleName+"_alignment_sorted.bam.bai"))
			remove_files(sampleTempFolder+"/"+sampleName+"_alignment*")
			#os.system("rm -f inputFastUniq "+prefix1+"_val_1.fq "+prefix2+"_val_2.fq  "+sampleName+"_trimmed_dedup_* "+sampleName+"_markedDuplicates.ba* "+sampleName+"_rg_added_sorted.bam "+sampleName+"*vcf.idx*")
			ctx.stage = "SNP annotation"
			listFiles(sampleTempFolder+"/*SNPs.vcf", sampleTempFolder+"/vcfFilesToExamine")
			runner.run("python3", installationDirectory+"src/scripts/snpCalling/utils/polyAn.py", sampleTempFolder+"/vcfFilesToExamine", self.cdsFileEntry.text(), self.annotationFileEntry.text())
			#os.system("rm vcfFilesToExamine *.dict *.fai *trimming_report.txt")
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

		results = []
		for dataset in self.onlyfiles:
			# Every sample starts from the batch's folder, and one failed sample never stops the batch.
			os.chdir(workingDirectory)
			ctx = batch.SampleContext((dataset[0].split("/"))[-1])
			try:
				processSample(dataset, ctx)
				results.append(batch.SampleResult(ctx.name, ok=True))
			except Exception as exc:   # not KeyboardInterrupt / SystemExit: those still stop the run
				results.append(batch.record_failure(ctx, exc, traceback.format_exc()))
				self.logArea.append("\n\nSample "+ctx.name+" FAILED in stage "+ctx.stage+": "+batch.short_reason(exc)+"\n")
				self.logArea.repaint()
			finally:
				ctx.close()
		os.chdir(workingDirectory)
		summary = batch.format_summary(results)
		batch.write_summary(outputFolder, results)
		print(summary)
		msg = QMessageBox()
		msg.setIcon(QMessageBox.Information if all(r.ok for r in results) else QMessageBox.Warning)
		msg.setWindowTitle("SNP calling finished")
		msg.setText(summary)
		msg.setStandardButtons(QMessageBox.Ok)
		msg.exec_()

		
		
		#os.system(installationDirectory+"src/conda/bin/python "+installationDirectory+"src/scripts/snpCalling/utils/polyAn.py "+self.inputFileEntry.text()+" "+self.cdsFileEntry.text()+" "+self.annotationFileEntry.text())
		#os.system("rm vcfFilesToExamine *.dict  mapped.bam  rg_added_sorted.bam *trimming_report.txt")
		#os.system("ls *_snpEffect.txt > file2Plot")
		#os.system(installationDirectory+"src/conda/bin/python "+installationDirectory+"src/scripts/snpCalling/utils/buildTable.py file2Plot")
		#os.system("mv  *_snpEffect.txt *_snpFreq.txt snpTable.txt "+outputFolder+"/" )




	def retranslateUi(self, Form):
		_translate = QtCore.QCoreApplication.translate
		Form.setWindowTitle(_translate("Form", "SNP calling tool"))
		self.label.setText(_translate("Form", "Input file"))
		self.inputFileButton.setText(_translate("Form", "Select files"))
		self.label_2.setText(_translate("Form", "CDS fasta file"))
		self.label_3.setText(_translate("Form", "Annotation gff file"))
		self.cdsFileButton.setText(_translate("Form", "Open file"))
		self.annotationFileButton.setText(_translate("Form", "Open file"))
		self.label_4.setText(_translate("Form", "Genome fasta file"))
		self.label_5.setText(_translate("Form", "Output folder"))
		self.genomeFileButton.setText(_translate("Form", "Open file"))
		self.outputFolderButton.setText(_translate("Form", "Open file"))
		self.label_6.setText(_translate("Form", "Number of threads"))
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
		self.label_7.setText(_translate("Form", "Base quality cutoff"))
		self.baseQualityCombo.setItemText(0, _translate("Form", "30"))
		self.baseQualityCombo.setItemText(1, _translate("Form", "31"))
		self.baseQualityCombo.setItemText(2, _translate("Form", "32"))
		self.baseQualityCombo.setItemText(3, _translate("Form", "33"))
		self.baseQualityCombo.setItemText(4, _translate("Form", "34"))
		self.baseQualityCombo.setItemText(5, _translate("Form", "35"))
		self.baseQualityCombo.setItemText(6, _translate("Form", "36"))
		self.baseQualityCombo.setItemText(7, _translate("Form", "37"))
		self.baseQualityCombo.setItemText(8, _translate("Form", "38"))
		self.baseQualityCombo.setItemText(9, _translate("Form", "39"))
		self.baseQualityCombo.setItemText(10, _translate("Form", "40"))
		self.baseQualityCombo.setItemText(11, _translate("Form", "29"))
		self.baseQualityCombo.setItemText(12, _translate("Form", "28"))
		self.baseQualityCombo.setItemText(13, _translate("Form", "27"))
		self.baseQualityCombo.setItemText(14, _translate("Form", "26"))
		self.baseQualityCombo.setItemText(15, _translate("Form", "25"))
		self.baseQualityCombo.setItemText(16, _translate("Form", "24"))
		self.baseQualityCombo.setItemText(17, _translate("Form", "23"))
		self.baseQualityCombo.setItemText(18, _translate("Form", "22"))
		self.baseQualityCombo.setItemText(19, _translate("Form", "21"))
		self.baseQualityCombo.setItemText(20, _translate("Form", "20"))
		self.baseQualityCombo.setItemText(21, _translate("Form", "19"))
		self.baseQualityCombo.setItemText(22, _translate("Form", "18"))
		self.baseQualityCombo.setItemText(23, _translate("Form", "17"))
		self.baseQualityCombo.setItemText(24, _translate("Form", "16"))
		self.baseQualityCombo.setItemText(25, _translate("Form", "15"))
		self.baseQualityCombo.setItemText(26, _translate("Form", "14"))
		self.baseQualityCombo.setItemText(27, _translate("Form", "13"))
		self.baseQualityCombo.setItemText(28, _translate("Form", "12"))
		self.baseQualityCombo.setItemText(29, _translate("Form", "11"))
		self.baseQualityCombo.setItemText(30, _translate("Form", "10"))
		self.baseQualityCombo.setItemText(31, _translate("Form", "9"))
		self.baseQualityCombo.setItemText(32, _translate("Form", "8"))
		self.baseQualityCombo.setItemText(33, _translate("Form", "7"))
		self.baseQualityCombo.setItemText(34, _translate("Form", "6"))
		self.baseQualityCombo.setItemText(35, _translate("Form", "5"))
		self.baseQualityCombo.setItemText(36, _translate("Form", "4"))
		self.baseQualityCombo.setItemText(37, _translate("Form", "3"))
		self.baseQualityCombo.setItemText(38, _translate("Form", "2"))
		self.baseQualityCombo.setItemText(39, _translate("Form", "1"))
		self.baseQualityCombo.setItemText(40, _translate("Form", "0"))
		self.label_8.setText(_translate("Form", "Log area"))
		self.runButton.setText(_translate("Form", "Run"))
		self.deduplicationCombo.setItemText(0, _translate("Form", "Yes"))
		self.deduplicationCombo.setItemText(1, _translate("Form", "No"))
		self.label_10.setText(_translate("Form", "Perform deduplication"))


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

