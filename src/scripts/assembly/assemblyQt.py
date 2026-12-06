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
# The pipeline itself, run without a window (#14, ADR-0007).
import assemblypipeline
import shutil
import traceback
import glob


class Ui_Form(object):
	def setupUi(self, Form,installationDirectory):
		ensure_tool_path(installationDirectory)
		self.installationDirectory = installationDirectory   # passed to the pipeline (#14)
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

		# The pipeline runs headless (#14, ADR-0007); this window passes it the run settings from
		# its dropdowns and shows what it reports. The batch folder is the first conf's folder.
		batchDir = os.path.dirname(configs[0].source_path)
		settings = assemblypipeline.RunSettings(
			threads=int(self.numThreadsCombo.currentText()),
			memory_gb=int(self.memoryCombo.currentText()),
			keep_intermediate=self.intermediateFilesCombo.currentText() == "Yes",
			installation_directory=self.installationDirectory,
			batch_dir=batchDir)

		def log(line):
			print(line)
			self.logArea.append(line)
			self.logArea.repaint()   # the window is blocked while the batch runs (#126)

		def on_sample(config):
			self.refreshTextArea(os.path.basename(config.source_path))

		results = assemblypipeline.assemble_batch(configs, settings, log=log, on_sample=on_sample)
		# The pipeline gives the working directory back; the file dialog opens in the batch folder
		# next time, as it did before #14.
		os.chdir(batchDir)
		msg = QMessageBox()
		msg.setIcon(QMessageBox.Information if batch.all_clean(results) else QMessageBox.Warning)
		msg.setWindowTitle("Assembly finished")
		msg.setText(batch.format_summary(results))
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

