# -*- coding: utf-8 -*-

# Form implementation generated from reading ui file '../Dropbox/Projects/GRACy/GRACy_UI/genotyping.ui'
#
# Created by: PyQt5 UI code generator 5.10.1
#
# WARNING! All changes made in this file will be lost!

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtWidgets import QFileDialog 
from PyQt5.QtWidgets import QInputDialog
from PyQt5.QtWidgets import QMessageBox

import sys
import os
import dataclasses
import traceback


# GRACy's bundled conda bins must be on PATH before any tool runs (issue #33):
# tools are invoked by absolute path, but wrappers such as varscan shell out to a
# bare `java` internally. See src/scripts/utils/toolpath.py.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "utils"))
from toolpath import ensure_tool_path
# The window scales as a whole on high-DPI displays (#108).
import uiscale
import batch
# The pipeline and the genotype plot, run without a window (#134, ADR-0007).
import genotypingpipeline
import scratchfolder
# The batch runs off the GUI thread (#139, as #126 does for assembly).
import qtbatch
import genotypeplot
from readpairs import accepted_names, get_prefix, pair_reads



class Ui_Form(object):
	def setupUi(self, Form,installationDirectory):
		self.installationDirectory = installationDirectory
		ensure_tool_path(installationDirectory)
		Form.setObjectName("Form")
		Form.resize(1072, 668)
		self.label = QtWidgets.QLabel(Form)
		self.label.setGeometry(QtCore.QRect(10, 10, 211, 20))
		self.label.setObjectName("label")
		self.label_2 = QtWidgets.QLabel(Form)
		self.label_2.setGeometry(QtCore.QRect(540, 10, 211, 20))
		self.label_2.setObjectName("label_2")
		self.label_3 = QtWidgets.QLabel(Form)
		self.label_3.setGeometry(QtCore.QRect(550, 80, 211, 20))
		self.label_3.setObjectName("label_3")
		self.label_4 = QtWidgets.QLabel(Form)
		self.label_4.setGeometry(QtCore.QRect(550, 160, 261, 20))
		self.label_4.setObjectName("label_4")
		self.label_5 = QtWidgets.QLabel(Form)
		self.label_5.setGeometry(QtCore.QRect(550, 240, 171, 20))
		self.label_5.setObjectName("label_5")
		self.label_6 = QtWidgets.QLabel(Form)
		self.label_6.setGeometry(QtCore.QRect(10, 330, 211, 20))
		self.label_6.setObjectName("label_6")
		self.outputFolderEntry = QtWidgets.QLineEdit(Form)
		self.outputFolderEntry.setGeometry(QtCore.QRect(540, 30, 361, 32))
		self.outputFolderEntry.setAlignment(QtCore.Qt.AlignRight|QtCore.Qt.AlignTrailing|QtCore.Qt.AlignVCenter)
		self.outputFolderEntry.setObjectName("outputFolderEntry")
		self.inputFileButton = QtWidgets.QPushButton(Form)
		self.inputFileButton.setGeometry(QtCore.QRect(400, 30, 112, 32))
		self.inputFileButton.setObjectName("inputFileButton")
		self.outputFolderButton = QtWidgets.QPushButton(Form)
		self.outputFolderButton.setGeometry(QtCore.QRect(920, 30, 112, 32))
		self.outputFolderButton.setObjectName("outputFolderButton")
		self.dbEntry = QtWidgets.QLineEdit(Form)
		self.dbEntry.setGeometry(QtCore.QRect(550, 100, 351, 32))
		self.dbEntry.setAlignment(QtCore.Qt.AlignRight|QtCore.Qt.AlignTrailing|QtCore.Qt.AlignVCenter)
		self.dbEntry.setObjectName("dbEntry")
		self.dbButton = QtWidgets.QPushButton(Form)
		self.dbButton.setGeometry(QtCore.QRect(920, 100, 112, 32))
		self.dbButton.setObjectName("dbButton")
		self.detectionThresholdEntry = QtWidgets.QLineEdit(Form)
		self.detectionThresholdEntry.setGeometry(QtCore.QRect(550, 180, 231, 32))
		self.detectionThresholdEntry.setAlignment(QtCore.Qt.AlignRight|QtCore.Qt.AlignTrailing|QtCore.Qt.AlignVCenter)
		self.detectionThresholdEntry.setObjectName("detectionThresholdEntry")
		self.numThreadsEntry = QtWidgets.QLineEdit(Form)
		self.numThreadsEntry.setGeometry(QtCore.QRect(550, 260, 151, 32))
		self.numThreadsEntry.setAlignment(QtCore.Qt.AlignRight|QtCore.Qt.AlignTrailing|QtCore.Qt.AlignVCenter)
		self.numThreadsEntry.setObjectName("numThreadsEntry")
		self.logArea = QtWidgets.QTextEdit(Form)
		self.logArea.setGeometry(QtCore.QRect(10, 350, 821, 291))
		self.logArea.setObjectName("logArea")
		self.label_7 = QtWidgets.QLabel(Form)
		self.label_7.setGeometry(QtCore.QRect(700, 290, 201, 211))
		self.label_7.setText("")
		self.label_7.setPixmap(QtGui.QPixmap("GRACy_easyinstall/src/GUI/IconsFinal/Classification.jpg"))
		self.label_7.setObjectName("label_7")
		self.genotypeButton = QtWidgets.QPushButton(Form)
		self.genotypeButton.setGeometry(QtCore.QRect(850, 570, 201, 32))
		self.genotypeButton.setObjectName("genotypeButton")
		self.plotButton = QtWidgets.QPushButton(Form)
		self.plotButton.setGeometry(QtCore.QRect(850, 610, 201, 32))
		self.plotButton.setObjectName("plotButton")
		self.selectedFilesArea = QtWidgets.QTextEdit(Form)
		self.selectedFilesArea.setGeometry(QtCore.QRect(10, 30, 381, 261))
		self.selectedFilesArea.setReadOnly(True)
		self.selectedFilesArea.setObjectName("selectedFilesArea")
		self.label_8 = QtWidgets.QLabel(Form)
		self.label_8.setGeometry(QtCore.QRect(820, 160, 231, 20))
		self.label_8.setObjectName("label_8")
		self.minimumReadsEntry = QtWidgets.QLineEdit(Form)
		self.minimumReadsEntry.setGeometry(QtCore.QRect(820, 180, 211, 32))
		self.minimumReadsEntry.setAlignment(QtCore.Qt.AlignRight|QtCore.Qt.AlignTrailing|QtCore.Qt.AlignVCenter)
		self.minimumReadsEntry.setObjectName("minimumReadsEntry")

		self.retranslateUi(Form)
		QtCore.QMetaObject.connectSlotsByName(Form)

		 #Addition to GUI generated by Qt designer
		self.inputFileButton.clicked.connect(self.selectFiles)
		self.outputFolderButton.clicked.connect(self.selectOutputFolder)
		self.dbButton.clicked.connect(self.selectDatabase)
		self.plotButton.clicked.connect(self.plotGenotypes)
		self.genotypeButton.clicked.connect(self.runGenotyping)
		self.batch = None
		qtbatch.guard_close(Form, lambda: self.batch is not None and self.batch.running)

	onlyfiles = []
	def selectFiles(self):
		# The chosen files are paired by name, not by position; if any can't be paired, the whole
		# selection is refused, naming them (#145).
		self.selectedFilesArea.clear()
		self.onlyfiles = []
		filenames,__ = QFileDialog.getOpenFileNames(None, "Select paired end fastq files","./","*.fastq *.fq")
		pairs, problems = pair_reads(filenames)
		if problems:
			msg = QMessageBox()
			msg.setIcon(QMessageBox.Warning)
			msg.setText("Some of the selected files couldn't be paired")
			msg.setWindowTitle("Warning")
			msg.setDetailedText("\n".join(problems) + "\n\n" + accepted_names())
			msg.setStandardButtons(QMessageBox.Ok)
			msg.exec_()
			return
		self.onlyfiles = pairs
		for a, _ in pairs:
			self.selectedFilesArea.append(get_prefix(a))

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

	def kmerDBFolder(self):
		"""Where the built-in k-mer databases are; a bare name in the database entry is a file here."""
		return self.installationDirectory+"src/scripts/genotyping/kmerDB/"

	def databasePath(self):
		"""The database entry as a path (#151): a full path as it is, a bare name in kmerDB/."""
		name = self.dbEntry.text()
		return name if os.path.isabs(name) else self.kmerDBFolder()+name

	def selectDatabase(self):
		# "Change DB" (#151): a file dialog opened in kmerDB/, so the built-in databases are there,
		# but a user's own database can be anywhere. One in kmerDB/ shows as its bare name, any
		# other as its full path; a cancelled dialog leaves the entry as it was.
		fileName, __ = QFileDialog.getOpenFileName(None, "Select kmer database", self.kmerDBFolder())
		if not fileName:
			return
		if os.path.dirname(os.path.abspath(fileName)) == os.path.abspath(self.kmerDBFolder()):
			fileName = os.path.basename(fileName)
		self.dbEntry.setText(fileName)

	def selectOutputFolder(self):
		folderName = QFileDialog.getExistingDirectory(None, "Select output folder","./")
		if folderName:   # a cancelled dialog leaves the entry as it was (#150)
			self.outputFolderEntry.setText(folderName)

	def runGenotyping(self):
		# The pipeline runs headless (#134, ADR-0007); this window passes it the read pairs it paired
		# and the run settings from its fields, and shows what it reports. The numbers are checked
		# before anything runs (#134): a typo used to crash the window or fail every sample mid-run.
		numbers = {}
		for name, entry, kind, label in (
				("threads", self.numThreadsEntry, int, "Number of threads"),   # the k-mer counting and the alignment (#149)
				("min_reads", self.minimumReadsEntry, int, "Minimum number of reads"),
				("detection_threshold", self.detectionThresholdEntry, float, "Minimum genotype frequency")):
			try:
				numbers[name] = kind(entry.text())
			except ValueError:
				msg = QMessageBox()
				msg.setIcon(QMessageBox.Warning)
				msg.setText(label+" must be "+("a whole number" if kind is int else "a number"))
				msg.setWindowTitle("Warning")
				msg.setDetailedText("%r isn't one. Nothing was run." % entry.text())
				msg.setStandardButtons(QMessageBox.Ok)
				msg.exec_()
				return

		settings = genotypingpipeline.RunSettings(
			batch_dir=self.outputFolderEntry.text(),
			db_file=self.databasePath(),
			min_reads=numbers["min_reads"],
			detection_threshold=numbers["detection_threshold"],
			threads=numbers["threads"],
			installation_directory=self.installationDirectory,
			scratch_dir=None)   # each batch gets its own, below (#152)

		problems = genotypingpipeline.check_inputs(self.onlyfiles, settings)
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
			# The pipeline deletes every *.jf, counts.txt and null in its scratch folder, so it never
			# works in a folder of the user's: a fresh one inside the output folder, removed when the
			# batch ends, finished or crashed, with a failed sample's partial ID card (#152, as #144).
			with scratchfolder.fresh(settings.batch_dir, "genotyping") as scratch:
				return genotypingpipeline.genotype_batch(
					self.onlyfiles, dataclasses.replace(settings, scratch_dir=scratch),
					log=log, on_sample=on_sample)

		self.batch = qtbatch.Batch(job)
		self.batch.line.connect(self.showLine)
		self.batch.sample.connect(lambda pair: self.refreshTextArea(get_prefix((pair[0].split("/"))[-1])))
		self.batch.finished.connect(self.batchFinished)
		self.batch.crashed.connect(self.batchCrashed)
		self.setRunning(True)
		self.batch.start()

	def setRunning(self, running):
		"""While a batch runs, nothing that would change it can be touched, Plot included (#139)."""
		for widget in (self.genotypeButton, self.plotButton, self.inputFileButton, self.outputFolderButton,
		               self.outputFolderEntry, self.dbEntry, self.dbButton, self.numThreadsEntry,
		               self.minimumReadsEntry, self.detectionThresholdEntry):
			widget.setEnabled(not running)
		self.genotypeButton.setText("Running\u2026" if running else "Genotype!")

	def showLine(self, line):
		print(line)
		self.logArea.append(line)

	def batchFinished(self, results):
		self.setRunning(False)
		msg = QMessageBox()
		# A sample with warnings (#237: a likely mixed infection) makes it a Warning, as in the other modules (#123).
		msg.setIcon(QMessageBox.Information if batch.all_clean(results) else QMessageBox.Warning)
		msg.setWindowTitle("Genotyping finished")
		msg.setText(batch.format_summary(results))
		msg.setStandardButtons(QMessageBox.Ok)
		msg.exec_()

	def batchCrashed(self, error, trace):
		self.setRunning(False)
		qtbatch.report_crash(self.showLine, "Genotyping", error, trace)

	def plotGenotypes(self):
		outputFolder = self.outputFolderEntry.text()
		if outputFolder.strip() == "":   # a blank entry: no folder chosen (#150)
			msg = QMessageBox()
			msg.setIcon(QMessageBox.Warning)
			msg.setText("An output folder should be selected.")
			msg.setWindowTitle("Warning")
			msg.setDetailedText("You should open the folder where all the produced output files will be saved")
			msg.setStandardButtons(QMessageBox.Ok)
			msg.exec_()
			return

		os.makedirs(outputFolder, exist_ok=True)
		numberOfPlots,__ = QFileDialog.getOpenFileNames(None,"Select IDcard file(s)","./")
		if not numberOfPlots:   # a cancel changes nothing (#168: it drew an empty plot)
			return

		outputFileName, ok = QInputDialog.getText(None, 'Text Input Dialog', 'Enter plot name:')
		if not ok or outputFileName.strip() == "":   # a cancel or no name (#168: it saved <folder>/.png)
			return

		outputFileName = outputFileName+".png"

		self.logArea.append("Preparing plot....")

		# The drawing runs without a window (#134): utils/genotypeplot.py. A slot that raises aborts
		# the window under PyQt 5.9, so a drawing error (a file that isn't an ID card, say) is a
		# Warning (#168): a user's wrong choice, not a batch crash.
		try:
			genotypeplot.plot_genotypes(numberOfPlots, self.outputFolderEntry.text()+"/"+outputFileName)
		except Exception as exc:   # not KeyboardInterrupt / SystemExit
			trace = traceback.format_exc()
			print(trace)
			self.logArea.append(trace+"\nPlot failed\n")
			msg = QMessageBox()
			msg.setIcon(QMessageBox.Warning)
			msg.setWindowTitle("Plot")
			msg.setText("The plot could not be drawn.")
			msg.setDetailedText(batch.short_reason(exc))
			msg.setStandardButtons(QMessageBox.Ok)
			msg.exec_()
			return

		self.logArea.append("Plot ready!\n")

	def retranslateUi(self, Form):
		_translate = QtCore.QCoreApplication.translate
		Form.setWindowTitle(_translate("Form", "Genotyping tool"))
		self.label.setText(_translate("Form", "Input files"))
		self.label_2.setText(_translate("Form", "Output folder"))
		self.label_3.setText(_translate("Form", "kmer database"))
		self.label_4.setText(_translate("Form", "Minimum genotype frequency"))
		self.label_5.setText(_translate("Form", "Number of threads"))
		self.label_6.setText(_translate("Form", "Log window"))
		self.outputFolderEntry.setPlaceholderText(_translate("Form", "No folder selected"))   # a hint, not text (#150)
		self.inputFileButton.setText(_translate("Form", "Select files"))
		self.outputFolderButton.setText(_translate("Form", "Open folder"))
		self.dbEntry.setText(_translate("Form", "mainDB_seqs_filtered.txt"))
		self.dbButton.setText(_translate("Form", "Change DB"))
		self.detectionThresholdEntry.setText(_translate("Form", "0.02"))
		self.numThreadsEntry.setText(_translate("Form", "8"))
		self.genotypeButton.setText(_translate("Form", "Genotype!"))
		self.plotButton.setText(_translate("Form", "Plot"))
		self.label_8.setText(_translate("Form", "Minimum number of reads"))
		self.minimumReadsEntry.setText(_translate("Form", "10"))


if __name__ == "__main__":
	import sys
	import signal
	# Ctrl-C in the terminal ends GRACy even mid-batch, when the window refuses to close (#139).
	signal.signal(signal.SIGINT, signal.SIG_DFL)
	uiscale.apply_qt_scaling()   # before the QApplication: Qt reads it at start-up (#108)
	app = QtWidgets.QApplication(sys.argv)
	Form = QtWidgets.QWidget()
	installationDirectory = sys.argv[1]
	ui = Ui_Form()
	ui.setupUi(Form,installationDirectory)
	Form.show()
	sys.exit(app.exec_())

