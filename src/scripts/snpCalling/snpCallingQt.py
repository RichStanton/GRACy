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
# The pipeline runs headless in utils/snpcallingpipeline.py (#135, ADR-0007); this window is a thin layer over it.
import snpcallingpipeline
# The batch runs off the GUI thread (#140, as #126 does for assembly).
import qtbatch
from readpairs import get_prefix
import batch


class Ui_Form(object):
	def setupUi(self, Form,installationDirectory):
		ensure_tool_path(installationDirectory)
		self.installationDirectory = installationDirectory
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
		self.batch = None
		qtbatch.guard_close(Form, lambda: self.batch is not None and self.batch.running)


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
		settings = snpcallingpipeline.RunSettings(
			threads=int(self.numThreadsCombo.currentText()),
			base_quality=int(self.baseQualityCombo.currentText()),
			deduplication=self.deduplicationCombo.currentText()=="Yes",
			reference_fasta=self.genomeFileEntry.text(),
			annotation_gff=self.annotationFileEntry.text(),
			cds_fasta=self.cdsFileEntry.text(),
			batch_dir=self.outputFolderEntry.text(),
			installation_directory=self.installationDirectory,
			scratch_dir=os.getcwd())
		problems = snpcallingpipeline.check_inputs(self.onlyfiles, settings)
		if problems:
			msg = QMessageBox()
			msg.setIcon(QMessageBox.Warning)
			msg.setText(problems[0].text)
			msg.setWindowTitle("Warning")
			msg.setDetailedText(problems[0].detail)
			msg.setStandardButtons(QMessageBox.Ok)
			msg.exec_()
			return

		def job(log, on_sample):
			return snpcallingpipeline.call_snps_batch(self.onlyfiles, settings, log=log, on_sample=on_sample)

		self.batch = qtbatch.Batch(job)
		self.batch.line.connect(self.showLine)
		self.batch.sample.connect(lambda pair: self.refreshTextArea(get_prefix((pair[0].split("/"))[-1])))
		self.batch.finished.connect(self.batchFinished)
		self.batch.crashed.connect(self.batchCrashed)
		self.setRunning(True)
		self.batch.start()

		#os.system(installationDirectory+"src/conda/bin/python "+installationDirectory+"src/scripts/snpCalling/utils/polyAn.py "+self.inputFileEntry.text()+" "+self.cdsFileEntry.text()+" "+self.annotationFileEntry.text())
		#os.system("rm vcfFilesToExamine *.dict  mapped.bam  rg_added_sorted.bam *trimming_report.txt")
		#os.system("ls *_snpEffect.txt > file2Plot")
		#os.system(installationDirectory+"src/conda/bin/python "+installationDirectory+"src/scripts/snpCalling/utils/buildTable.py file2Plot")
		#os.system("mv  *_snpEffect.txt *_snpFreq.txt snpTable.txt "+outputFolder+"/" )




	def setRunning(self, running):
		"""While a batch runs, nothing that would change it can be touched (#140)."""
		for widget in (self.runButton, self.inputFileButton, self.numThreadsCombo, self.baseQualityCombo,
		               self.deduplicationCombo, self.genomeFileEntry, self.cdsFileEntry, self.annotationFileEntry,
		               self.outputFolderEntry, self.genomeFileButton, self.cdsFileButton, self.annotationFileButton,
		               self.outputFolderButton):
			widget.setEnabled(not running)
		self.runButton.setText("Running\u2026" if running else "Run")

	def showLine(self, line):
		print(line)   # the terminal too (#170), so it also gets a crash's traceback
		self.logArea.append(line)

	def batchFinished(self, results):
		self.setRunning(False)
		msg = QMessageBox()
		msg.setIcon(QMessageBox.Information if all(r.ok for r in results) else QMessageBox.Warning)
		msg.setWindowTitle("SNP calling finished")
		msg.setText(batch.format_summary(results))
		msg.setStandardButtons(QMessageBox.Ok)
		msg.exec_()

	def batchCrashed(self, error, trace):
		self.setRunning(False)
		qtbatch.report_crash(self.showLine, "SNP calling", error, trace)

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
	import signal
	# Ctrl-C in the terminal ends GRACy even mid-batch, when the window refuses to close (#140).
	signal.signal(signal.SIGINT, signal.SIG_DFL)
	uiscale.apply_qt_scaling()   # before the QApplication: Qt reads it at start-up (#108)
	app = QtWidgets.QApplication(sys.argv)
	Form = QtWidgets.QWidget()
	installationDirectory = sys.argv[1]
	ui = Ui_Form()
	ui.setupUi(Form,installationDirectory)
	Form.show()
	sys.exit(app.exec_())

