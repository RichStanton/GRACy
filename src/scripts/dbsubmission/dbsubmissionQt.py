# -*- coding: utf-8 -*-

# Form implementation generated from reading ui file '../Dropbox/Projects/GRACy/GRACy_UI/dbsubmission.ui'
#
# Created by: PyQt5 UI code generator 5.10.1
#
# WARNING! All changes made in this file will be lost!

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtWidgets import QFileDialog 
from PyQt5.QtWidgets import QMessageBox
from PyQt5.QtWidgets import QInputDialog
import os,sys


# GRACy's bundled conda bins must be on PATH before any tool runs (issue #33):
# tools are invoked by absolute path, but wrappers such as varscan shell out to a
# bare `java` internally. See src/scripts/utils/toolpath.py.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "utils"))
from toolpath import ensure_tool_path
# The window scales as a whole on high-DPI displays (#108).
import uiscale
# The pipeline runs headless in utils/dbsubmissionpipeline.py (#137, ADR-0007); this window is a thin layer over it.
import dbsubmissionpipeline
# The batch runs off the GUI thread (#142, as #126 does for assembly).
import qtbatch
from toolrunner import HIDDEN

# Closing mid-batch is refused (#142 decision 3); for ENA, say what stopping would leave behind (#173).
CLOSE_REFUSED = qtbatch.CLOSE_REFUSED + (
	"\n\nAnything already sent to ENA (a new project, samples, reads) stays there. If you stop it now, "
	"accessionNumbersTable.txt isn't written: copy the accessions from the log first.")
from readpairs import accepted_names, get_prefix, pair_reads
import batch


class Ui_Form(object):
	def setupUi(self, Form,installationDirectory):
		ensure_tool_path(installationDirectory)
		self.installationDirectory = installationDirectory
		Form.setObjectName("Form")
		Form.resize(1163, 619)
		self.label = QtWidgets.QLabel(Form)
		self.label.setGeometry(QtCore.QRect(20, 20, 281, 20))
		self.label.setObjectName("label")
		self.sampleToSubmitButton = QtWidgets.QPushButton(Form)
		self.sampleToSubmitButton.setGeometry(QtCore.QRect(330, 40, 112, 32))
		self.sampleToSubmitButton.setObjectName("sampleToSubmitButton")
		self.projectInfoButton = QtWidgets.QPushButton(Form)
		self.projectInfoButton.setGeometry(QtCore.QRect(1030, 40, 112, 32))
		self.projectInfoButton.setObjectName("projectInfoButton")
		self.label_3 = QtWidgets.QLabel(Form)
		self.label_3.setGeometry(QtCore.QRect(780, 20, 281, 20))
		self.label_3.setObjectName("label_3")
		self.projectInfoEntry = QtWidgets.QLineEdit(Form)
		self.projectInfoEntry.setGeometry(QtCore.QRect(780, 40, 241, 32))
		self.projectInfoEntry.setObjectName("projectInfoEntry")
		self.sampleInfoButton = QtWidgets.QPushButton(Form)
		self.sampleInfoButton.setGeometry(QtCore.QRect(1030, 110, 112, 32))
		self.sampleInfoButton.setObjectName("sampleInfoButton")
		self.label_4 = QtWidgets.QLabel(Form)
		self.label_4.setGeometry(QtCore.QRect(780, 90, 281, 20))
		self.label_4.setObjectName("label_4")
		self.sampleInfoEntry = QtWidgets.QLineEdit(Form)
		self.sampleInfoEntry.setGeometry(QtCore.QRect(780, 110, 241, 32))
		self.sampleInfoEntry.setObjectName("sampleInfoEntry")
		self.readsInfoButton = QtWidgets.QPushButton(Form)
		self.readsInfoButton.setGeometry(QtCore.QRect(1030, 190, 112, 32))
		self.readsInfoButton.setObjectName("readsInfoButton")
		self.label_5 = QtWidgets.QLabel(Form)
		self.label_5.setGeometry(QtCore.QRect(780, 170, 281, 20))
		self.label_5.setObjectName("label_5")
		self.readsInfoEntry = QtWidgets.QLineEdit(Form)
		self.readsInfoEntry.setGeometry(QtCore.QRect(780, 190, 241, 32))
		self.readsInfoEntry.setObjectName("readsInfoEntry")
		self.label_6 = QtWidgets.QLabel(Form)
		self.label_6.setGeometry(QtCore.QRect(470, 280, 141, 20))
		self.label_6.setObjectName("label_6")
		self.usernameEntry = QtWidgets.QLineEdit(Form)
		self.usernameEntry.setGeometry(QtCore.QRect(470, 300, 171, 32))
		self.usernameEntry.setObjectName("usernameEntry")
		self.passwordEntry = QtWidgets.QLineEdit(Form)
		self.passwordEntry.setGeometry(QtCore.QRect(660, 300, 171, 32))
		self.passwordEntry.setEchoMode(QtWidgets.QLineEdit.Password)
		self.passwordEntry.setObjectName("passwordEntry")
		self.label_7 = QtWidgets.QLabel(Form)
		self.label_7.setGeometry(QtCore.QRect(660, 280, 141, 20))
		self.label_7.setObjectName("label_7")
		self.outputFolderLabel = QtWidgets.QLabel(Form)   # the batch folder, chosen (#163)
		self.outputFolderLabel.setGeometry(QtCore.QRect(850, 280, 171, 20))
		self.outputFolderLabel.setObjectName("outputFolderLabel")
		self.outputFolderEntry = QtWidgets.QLineEdit(Form)
		self.outputFolderEntry.setGeometry(QtCore.QRect(850, 300, 171, 32))
		self.outputFolderEntry.setAlignment(QtCore.Qt.AlignRight|QtCore.Qt.AlignTrailing|QtCore.Qt.AlignVCenter)
		self.outputFolderEntry.setObjectName("outputFolderEntry")
		self.outputFolderButton = QtWidgets.QPushButton(Form)
		self.outputFolderButton.setGeometry(QtCore.QRect(1030, 300, 112, 32))
		self.outputFolderButton.setObjectName("outputFolderButton")
		self.newProjectCombo = QtWidgets.QComboBox(Form)
		self.newProjectCombo.setGeometry(QtCore.QRect(530, 40, 90, 28))
		self.newProjectCombo.setObjectName("newProjectCombo")
		self.newProjectCombo.addItem("")
		self.newProjectCombo.addItem("")
		self.label_8 = QtWidgets.QLabel(Form)
		self.label_8.setGeometry(QtCore.QRect(530, 20, 171, 20))
		self.label_8.setObjectName("label_8")
		self.newSampleCombo = QtWidgets.QComboBox(Form)
		self.newSampleCombo.setGeometry(QtCore.QRect(530, 110, 90, 28))
		self.newSampleCombo.setObjectName("newSampleCombo")
		self.newSampleCombo.addItem("")
		self.newSampleCombo.addItem("")
		self.label_9 = QtWidgets.QLabel(Form)
		self.label_9.setGeometry(QtCore.QRect(530, 90, 191, 20))
		self.label_9.setObjectName("label_9")
		self.testSubmissionCombo = QtWidgets.QComboBox(Form)
		self.testSubmissionCombo.setGeometry(QtCore.QRect(530, 190, 90, 28))
		self.testSubmissionCombo.setObjectName("testSubmissionCombo")
		self.testSubmissionCombo.addItem("")
		self.testSubmissionCombo.addItem("")
		self.label_10 = QtWidgets.QLabel(Form)
		self.label_10.setGeometry(QtCore.QRect(530, 170, 161, 20))
		self.label_10.setObjectName("label_10")
		self.label_11 = QtWidgets.QLabel(Form)
		self.label_11.setGeometry(QtCore.QRect(20, 340, 76, 20))
		self.label_11.setObjectName("label_11")
		self.logArea = QtWidgets.QTextEdit(Form)
		self.logArea.setGeometry(QtCore.QRect(20, 360, 911, 241))
		self.logArea.setObjectName("logArea")
		self.label_12 = QtWidgets.QLabel(Form)
		self.label_12.setGeometry(QtCore.QRect(950, 350, 211, 221))
		self.label_12.setText("")
		self.label_12.setPixmap(QtGui.QPixmap(installationDirectory+"src/GUI/IconsFinal/DB.jpg"))
		self.label_12.setObjectName("label_12")
		self.pushButton_6 = QtWidgets.QPushButton(Form)
		self.pushButton_6.setGeometry(QtCore.QRect(950, 570, 201, 32))
		self.pushButton_6.setObjectName("pushButton_6")
		self.selectedFilesArea = QtWidgets.QTextEdit(Form)
		self.selectedFilesArea.setGeometry(QtCore.QRect(20, 40, 301, 291))
		self.selectedFilesArea.setObjectName("selectedFilesArea")

		self.retranslateUi(Form)
		QtCore.QMetaObject.connectSlotsByName(Form)

		#Addition to GUI generated by Qt designer
		self.projectInfoButton.clicked.connect(self.selectProjectTable)
		self.sampleInfoButton.clicked.connect(self.selectSampleTable)
		self.readsInfoButton.clicked.connect(self.selectReadsInfo)
		self.sampleToSubmitButton.clicked.connect(self.selectFiles)
		self.outputFolderButton.clicked.connect(self.selectOutputFolder)
		self.pushButton_6.clicked.connect(self.submitSamples)
		self.batch = None
		self.batchPassword = ""
		qtbatch.guard_close(Form, lambda: self.batch is not None and self.batch.running, message=CLOSE_REFUSED)


	onlyfiles = []
	ifolder = ""


	def selectFiles(self):
		# The chosen files are paired by name, not by position; if any can't be paired, the whole
		# selection is refused, naming them (#145).
		self.selectedFilesArea.clear()
		self.onlyfiles = []
		filenames,__ = QFileDialog.getOpenFileNames(None, "Select paired end fastq files","./","*.fastq.gz *.fq.gz")
		pairs, problems = pair_reads(filenames, gz=True)
		if problems:
			msg = QMessageBox()
			msg.setIcon(QMessageBox.Warning)
			msg.setText("Some of the selected files couldn't be paired")
			msg.setWindowTitle("Warning")
			msg.setDetailedText("\n".join(problems) + "\n\n" + accepted_names(gz=True))
			msg.setStandardButtons(QMessageBox.Ok)
			msg.exec_()
			return
		self.onlyfiles = pairs
		for a, _ in pairs:
			self.selectedFilesArea.append(get_prefix(a, gz=True))
		self.ifolder = "/".join((self.onlyfiles[0][0].split("/"))[0:-1])

	def refreshTextArea(self,selected):
		self.selectedFilesArea.clear()
		for item in self.onlyfiles:
			if "_1.fastq.gz" in item[0]:

				if (item[0].replace("_1.fastq.gz","").split("/"))[-1] == selected:
					self.selectedFilesArea.append((item[0].replace("_1.fastq.gz","").split("/")[-1])+"  <--- ")
				else:
					self.selectedFilesArea.append((item[0].replace("_1.fastq.gz","").split("/")[-1]))
			if "R1_001.fastq.gz" in item[0]:
				if (item[0].replace("_R1_001.fastq.gz","").split("/"))[-1] == selected:
					self.selectedFilesArea.append((item[0].replace("_R1_001.fastq.gz","").split("/"))[-1]+"  <---")
				else:
					self.selectedFilesArea.append((item[0].replace("_R1_001.fastq.gz","").split("/"))[-1])
			if "_1.fq.gz" in item[0]:
				if (item[0].replace("_1.fq.gz","").split("/"))[-1] == selected:
					self.selectedFilesArea.append((item[0].replace("_1.fq.gz","").split("/"))[-1]+"  <---")
				else:
					self.selectedFilesArea.append((item[0].replace("_1.fq.gz","").split("/"))[-1])
			if "R1_001.fq.gz" in item[0]:
				if (item[0].replace("_R1_001.fq.gz","").split("/"))[-1] == selected:
					self.selectedFilesArea.append((item[0].replace("_R1_001.fq.gz","").split("/"))[-1]+"  <---")
				else:
					self.selectedFilesArea.append((item[0].replace("_R1_001.fq.gz","").split("/"))[-1])
			
		

	def selectProjectTable(self):
		filename,__ = QFileDialog.getOpenFileName(None,"Select project info file","./")
		self.projectInfoEntry.setText(filename)

	def selectSampleTable(self):
		filename,__ = QFileDialog.getOpenFileName(None,"Select sample info file","./")
		self.sampleInfoEntry.setText(filename)

	def selectReadsInfo(self):
		filename,__ = QFileDialog.getOpenFileName(None,"Select reads info file","./")
		self.readsInfoEntry.setText(filename)

	def selectOutputFolder(self):
		folderName = QFileDialog.getExistingDirectory(None, "Select output folder","./")
		if folderName:   # a cancelled dialog leaves the entry as it was (#150)
			self.outputFolderEntry.setText(folderName)

	def stopAction(self, text, detail):
		"""An error before the per-sample loop: nothing was submitted for any sample. The action stops
		with a dialog and the app stays open (ADR-0004 decision 2)."""
		print(text+"\n"+detail)
		self.logArea.append(text+"\n")
		msg = QMessageBox()
		msg.setIcon(QMessageBox.Warning)
		msg.setWindowTitle("ENA submission stopped")
		msg.setText(text)
		msg.setDetailedText(detail)
		msg.setStandardButtons(QMessageBox.Ok)
		msg.exec_()


	def submitSamples(self):
		settings = dbsubmissionpipeline.RunSettings(
			test_submission=self.testSubmissionCombo.currentText()=="Yes",
			new_project=self.newProjectCombo.currentText()=="Yes",
			new_samples=self.newSampleCombo.currentText()=="Yes",
			project_table=self.projectInfoEntry.text(),
			sample_table=self.sampleInfoEntry.text(),
			reads_table=self.readsInfoEntry.text(),
			username=self.usernameEntry.text(),
			password=self.passwordEntry.text(),   # a secret: never logged (the runner shows it as <hidden>, #50)
			batch_dir=self.outputFolderEntry.text(),   # the record of the submission goes here (#163)
			input_dir=self.ifolder,
			installation_directory=self.installationDirectory)
		problems = dbsubmissionpipeline.check_inputs(self.onlyfiles, settings)
		if problems:
			msg = QMessageBox()
			msg.setIcon(QMessageBox.Warning)
			msg.setText(problems[0].text)
			msg.setWindowTitle("Warning")
			msg.setDetailedText(problems[0].detail)
			msg.setStandardButtons(QMessageBox.Ok)
			msg.exec_()
			return

		# The pre-loop stops are expected (#137): the job hands them back rather than raising, so they
		# get today's Warning, not the crash report (#142 decision 1).
		def job(log, on_sample):
			try:
				return dbsubmissionpipeline.submit_batch(self.onlyfiles, settings, log=log, on_sample=on_sample)
			except dbsubmissionpipeline.SubmissionStopped as exc:
				return exc

		self.batchPassword = settings.password
		self.batch = qtbatch.Batch(job)
		self.batch.line.connect(self.showLine)
		self.batch.sample.connect(lambda pair: self.refreshTextArea(get_prefix((pair[0].split("/"))[-1], gz=True)))
		self.batch.finished.connect(self.batchFinished)
		self.batch.crashed.connect(self.batchCrashed)
		self.setRunning(True)
		self.batch.start()

	def setRunning(self, running):
		"""While a batch runs, nothing that would change it can be touched (#142)."""
		for widget in (self.pushButton_6, self.sampleToSubmitButton, self.projectInfoButton, self.sampleInfoButton,
		               self.readsInfoButton, self.projectInfoEntry, self.sampleInfoEntry, self.readsInfoEntry,
		               self.usernameEntry, self.passwordEntry, self.testSubmissionCombo, self.newProjectCombo,
		               self.newSampleCombo, self.outputFolderEntry, self.outputFolderButton):
			widget.setEnabled(not running)
		self.pushButton_6.setText("Running\u2026" if running else "Submit")

	def hidePassword(self, text):
		"""The run's password as <hidden>, as the tool runner shows it (#50): before anything is shown (#142)."""
		return text.replace(self.batchPassword, HIDDEN) if self.batchPassword else text

	def showLine(self, line):
		print(line)
		self.logArea.append(line)

	def batchFinished(self, results):
		self.setRunning(False)
		if isinstance(results, dbsubmissionpipeline.SubmissionStopped):
			self.stopAction(self.hidePassword(results.text), self.hidePassword(results.detail))
			return
		msg = QMessageBox()
		msg.setIcon(QMessageBox.Information if all(r.ok for r in results) else QMessageBox.Warning)
		msg.setWindowTitle("ENA submission finished")
		msg.setText(batch.format_summary(results))
		msg.setStandardButtons(QMessageBox.Ok)
		msg.exec_()

	def batchCrashed(self, error, trace):
		self.setRunning(False)
		qtbatch.report_crash(self.showLine, "ENA submission", self.hidePassword(error), self.hidePassword(trace))

	def retranslateUi(self, Form):
		_translate = QtCore.QCoreApplication.translate
		Form.setWindowTitle(_translate("Form", "Sequencing data submission tool"))
		self.label.setText(_translate("Form", "Samples to submit"))
		self.sampleToSubmitButton.setText(_translate("Form", "Open file"))
		self.projectInfoButton.setText(_translate("Form", "Open file"))
		self.label_3.setText(_translate("Form", "Project info table"))
		self.sampleInfoButton.setText(_translate("Form", "Open file"))
		self.label_4.setText(_translate("Form", "Samples info table"))
		self.readsInfoButton.setText(_translate("Form", "Open file"))
		self.label_5.setText(_translate("Form", "Read datasets info table"))
		self.label_6.setText(_translate("Form", "ENA username"))
		self.label_7.setText(_translate("Form", "ENA password"))
		self.outputFolderLabel.setText(_translate("Form", "Output folder"))
		self.outputFolderButton.setText(_translate("Form", "Open folder"))
		self.outputFolderEntry.setPlaceholderText(_translate("Form", "No folder selected"))   # a hint, not text (#150)
		self.newProjectCombo.setItemText(0, _translate("Form", "Yes"))
		self.newProjectCombo.setItemText(1, _translate("Form", "No"))
		self.label_8.setText(_translate("Form", "Create new project"))
		self.newSampleCombo.setItemText(0, _translate("Form", "Yes"))
		self.newSampleCombo.setItemText(1, _translate("Form", "No"))
		self.label_9.setText(_translate("Form", "Create new sample(s)"))
		self.testSubmissionCombo.setItemText(0, _translate("Form", "Yes"))
		self.testSubmissionCombo.setItemText(1, _translate("Form", "No"))
		self.label_10.setText(_translate("Form", "Test submission"))
		self.label_11.setText(_translate("Form", "Log area"))
		self.pushButton_6.setText(_translate("Form", "Submit"))


if __name__ == "__main__":
	import sys
	import signal
	# Ctrl-C in the terminal ends GRACy even mid-batch, when the window refuses to close (#142).
	signal.signal(signal.SIGINT, signal.SIG_DFL)
	uiscale.apply_qt_scaling()   # before the QApplication: Qt reads it at start-up (#108)
	app = QtWidgets.QApplication(sys.argv)
	Form = QtWidgets.QWidget()
	installationDirectory = sys.argv[1]
	ui = Ui_Form()
	ui.setupUi(Form,installationDirectory)
	Form.show()
	sys.exit(app.exec_())

