# -*- coding: utf-8 -*-

# Form implementation generated from reading ui file '../Dropbox/Projects/GRACy/GRACy_UI/assembly.ui'
#
# Created by: PyQt5 UI code generator 5.10.1
#
# WARNING! All changes made in this file will be lost!

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtWidgets import QFileDialog 
from PyQt5.QtWidgets import QMessageBox

import sys,os

# GRACy's bundled conda bins must be on PATH before any tool runs (issue #33):
# tools are invoked by absolute path, but wrappers such as varscan shell out to a
# bare `java` internally. See src/scripts/utils/toolpath.py.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "utils"))
from toolpath import ensure_tool_path
# The window scales as a whole on high-DPI displays (#108).
import uiscale
# Each conf is read by key and checked before any sample runs (#15).
import assemblyconf
import batch
import pathcheck
# The pipeline itself, run without a window (#14, ADR-0007).
import assemblypipeline
# It runs off the GUI thread, so the window repaints and answers while it does (#126).
import qtbatch


class CreateSamplesDialog(QtWidgets.QDialog):
	"""Create a batch's confs from read files (#191): the assembly reads, optional fill reads, a template
	conf and an output folder; a preview and the problems, from assemblyconf.plan_confs. Create writes
	the confs (only with no problems) and accepts; `written` then lists them. Cancel writes nothing."""

	COLUMNS = ("Sample", "Assembly reads", "Fill reads", "Fill reads from", "Note")

	def __init__(self, parent=None):
		super().__init__(parent)
		self.setWindowTitle("Create samples from reads")
		self.resize(820, 560)
		self.assemblyReads, self.fillReads, self.written = [], [], []
		layout = QtWidgets.QVBoxLayout(self)
		grid = QtWidgets.QGridLayout()
		layout.addLayout(grid)

		self.assemblyLabel = QtWidgets.QLabel()
		self.assemblyButton = QtWidgets.QPushButton("Select assembly reads\u2026")
		grid.addWidget(QtWidgets.QLabel("Assembly reads"), 0, 0)
		grid.addWidget(self.assemblyLabel, 0, 1)
		grid.addWidget(self.assemblyButton, 0, 2)

		self.fillLabel = QtWidgets.QLabel()
		self.fillButton = QtWidgets.QPushButton("Select fill reads\u2026")
		grid.addWidget(QtWidgets.QLabel("Fill reads (optional)"), 1, 0)
		grid.addWidget(self.fillLabel, 1, 1)
		grid.addWidget(self.fillButton, 1, 2)
		self.noFillBox = QtWidgets.QCheckBox("No fill reads (turn off Refine assembly)")
		grid.addWidget(self.noFillBox, 2, 1)

		self.templateEntry = QtWidgets.QLineEdit(assemblyconf.DEFAULT_TEMPLATE)
		self.templateButton = QtWidgets.QPushButton("Choose\u2026")
		grid.addWidget(QtWidgets.QLabel("Template conf"), 3, 0)
		grid.addWidget(self.templateEntry, 3, 1)
		grid.addWidget(self.templateButton, 3, 2)

		self.outputEntry = QtWidgets.QLineEdit()
		self.outputEntry.setPlaceholderText("No folder selected")   # a hint, not text (#150)
		self.outputButton = QtWidgets.QPushButton("Choose\u2026")
		grid.addWidget(QtWidgets.QLabel("Output folder"), 4, 0)
		grid.addWidget(self.outputEntry, 4, 1)
		grid.addWidget(self.outputButton, 4, 2)
		grid.addWidget(QtWidgets.QLabel("The confs are written here, and it becomes the batch folder: "
		                                "each sample's output goes in a folder named after it."), 5, 1)

		self.preview = QtWidgets.QTableWidget(0, len(self.COLUMNS))
		self.preview.setHorizontalHeaderLabels(self.COLUMNS)
		self.preview.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
		self.preview.horizontalHeader().setStretchLastSection(True)
		layout.addWidget(self.preview)
		layout.addWidget(QtWidgets.QLabel("Problems"))
		self.problemsArea = QtWidgets.QPlainTextEdit()
		self.problemsArea.setReadOnly(True)
		self.problemsArea.setMaximumHeight(110)
		layout.addWidget(self.problemsArea)

		buttons = QtWidgets.QDialogButtonBox()
		self.createButton = buttons.addButton("Create", QtWidgets.QDialogButtonBox.AcceptRole)
		buttons.addButton(QtWidgets.QDialogButtonBox.Cancel)
		layout.addWidget(buttons)

		self.assemblyButton.clicked.connect(self.pickAssemblyReads)
		self.fillButton.clicked.connect(self.pickFillReads)
		self.templateButton.clicked.connect(self.pickTemplate)
		self.outputButton.clicked.connect(self.pickOutput)
		self.noFillBox.toggled.connect(self.refresh)
		self.templateEntry.textChanged.connect(self.refresh)
		self.outputEntry.textChanged.connect(self.refresh)
		self.createButton.clicked.connect(self.create)
		buttons.rejected.connect(self.reject)
		self.refresh()

	def pickAssemblyReads(self):
		paths, __ = QFileDialog.getOpenFileNames(self, "Select the assembly reads (both mates)", "./")
		if paths:
			self.setAssemblyReads(paths)

	def pickFillReads(self):
		paths, __ = QFileDialog.getOpenFileNames(self, "Select the fill reads (both mates)", "./")
		if paths:
			self.setFillReads(paths)

	def pickTemplate(self):
		path, __ = QFileDialog.getOpenFileName(self, "Select the template conf", self.templateEntry.text())
		if path:
			self.templateEntry.setText(path)

	def pickOutput(self):
		folder = QFileDialog.getExistingDirectory(self, "Select the output folder (the batch folder)", "./")
		if folder:
			self.outputEntry.setText(folder)

	def setAssemblyReads(self, paths):
		self.assemblyReads = list(paths)
		self.refresh()

	def setFillReads(self, paths):
		self.fillReads = list(paths)
		self.refresh()

	def options(self):
		noFill = self.noFillBox.isChecked()
		return dict(fill=[] if noFill else self.fillReads, no_fill=noFill,
		            template=self.templateEntry.text().strip(), out=self.outputEntry.text().strip())

	def refresh(self, *args):
		"""The preview and the problems for what's chosen now; Create only with no problems."""
		self.fillButton.setEnabled(not self.noFillBox.isChecked())
		plan = assemblyconf.plan_confs(self.assemblyReads, **self.options())
		self.assemblyLabel.setText("%d files, %d pairs" % (len(self.assemblyReads), len(plan.confs)))
		self.fillLabel.setText("%d files" % len(self.fillReads) if self.fillReads else
		                       "none selected: the _dd pair's sibling without _dd, else the assembly reads")
		self.preview.setRowCount(len(plan.confs))
		for row, conf in enumerate(plan.confs):
			fill = ("%s  %s" % (os.path.basename(conf.fill1), os.path.basename(conf.fill2))) if conf.fill1 else "-"
			cells = (conf.name, "%s  %s" % (os.path.basename(conf.read1), os.path.basename(conf.read2)), fill,
			         conf.fill_from, assemblyconf.EXISTING_OUTPUT if conf.has_output else "")
			for column, text in enumerate(cells):
				self.preview.setItem(row, column, QtWidgets.QTableWidgetItem(text))
		self.preview.resizeColumnsToContents()
		self.problemsArea.setPlainText("\n".join(plan.problems + plan.unused_fill))
		self.createButton.setEnabled(not plan.problems)

	def create(self):
		plan, self.written = assemblyconf.confs_from_reads(self.assemblyReads, **self.options())
		if plan.problems:   # something changed on disk since the preview
			self.problemsArea.setPlainText("\n".join(plan.problems))
			self.createButton.setEnabled(False)
			return
		self.accept()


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
		self.createSamplesButton = QtWidgets.QPushButton(Form)   # #191
		self.createSamplesButton.setGeometry(QtCore.QRect(405, 80, 152, 50))
		self.createSamplesButton.setObjectName("createSamplesButton")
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
		self.createSamplesButton.clicked.connect(self.createSamples)
		self.form = Form
		self.runButton.clicked.connect(self.performAssembly)
		self.batch = None
		qtbatch.guard_close(Form, lambda: self.batch is not None and self.batch.running)

	confFiles = []

	def selectFiles(self):
		filenames, __ = QFileDialog.getOpenFileNames(None,"Select configuration file list","./")
		for filename in filenames:
			self.selectedFilesArea.append((filename.split("/"))[-1])
		self.confFiles = filenames

	def createSamples(self):
		"""#191: confs made from read files, by the dialog, replace the selection and are checked."""
		dialog = CreateSamplesDialog(self.form)
		if dialog.exec_() != QtWidgets.QDialog.Accepted or not dialog.written:
			return
		self.confFiles = list(dialog.written)
		self.selectedFilesArea.clear()
		for path in self.confFiles:
			self.selectedFilesArea.append(os.path.basename(path))
		self.showLine("\nCreated %d configuration files in %s:\n%s" % (
			len(self.confFiles), os.path.dirname(self.confFiles[0]), "\n".join(self.confFiles)))
		try:
			assemblyconf.load_all(self.confFiles)
		except assemblyconf.ConfigError as exc:
			self.showLine("The configuration files have problems:\n" + "\n".join(exc.problems))
			return
		self.showLine("All %d configuration files pass the check." % len(self.confFiles))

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
		problem = pathcheck.folder_problem(
			batchDir, pathcheck.ASSEMBLY,
			what="The path of the configuration files' folder, where the results go,",
			advice="Move them to a folder")
		if problem:   # the tools would fail partway through the first sample (#284)
			self.showLine("\nNothing was run. " + problem + "\n")
			msg = QMessageBox()
			msg.setIcon(QMessageBox.Warning)
			msg.setWindowTitle("Warning")
			msg.setText("Nothing was run. " + problem)
			msg.setStandardButtons(QMessageBox.Ok)
			msg.exec_()
			return
		settings = assemblypipeline.RunSettings(
			threads=int(self.numThreadsCombo.currentText()),
			memory_gb=int(self.memoryCombo.currentText()),
			keep_intermediate=self.intermediateFilesCombo.currentText() == "Yes",
			installation_directory=self.installationDirectory,
			batch_dir=batchDir)

		def job(log, on_sample):
			return assemblypipeline.assemble_batch(configs, settings, log=log, on_sample=on_sample)

		self.batch = qtbatch.Batch(job)
		self.batch.line.connect(self.showLine)
		self.batch.sample.connect(lambda config: self.refreshTextArea(os.path.basename(config.source_path)))
		self.batch.finished.connect(lambda results: self.batchFinished(batchDir, results))
		self.batch.crashed.connect(self.batchCrashed)
		self.setRunning(True)
		self.batch.start()

	def setRunning(self, running):
		"""While a batch runs, nothing that would change it can be touched (#126)."""
		for widget in (self.runButton, self.inputFileButton, self.createSamplesButton, self.numThreadsCombo, self.memoryCombo,
		               self.intermediateFilesCombo):
			widget.setEnabled(not running)
		self.runButton.setText("Running\u2026" if running else "Run")

	def showLine(self, line):
		print(line)
		self.logArea.append(line)

	def batchFinished(self, batchDir, results):
		# The pipeline gives the working directory back; the file dialog opens in the batch folder
		# next time, as it did before #14.
		os.chdir(batchDir)
		self.setRunning(False)
		msg = QMessageBox()
		msg.setIcon(QMessageBox.Information if batch.all_clean(results) else QMessageBox.Warning)
		msg.setWindowTitle("Assembly finished")
		msg.setText(batch.format_summary(results))
		msg.setStandardButtons(QMessageBox.Ok)
		msg.exec_()

	def batchCrashed(self, error, trace):
		self.setRunning(False)
		qtbatch.report_crash(self.showLine, "Assembly", error, trace)

	def retranslateUi(self, Form):
		_translate = QtCore.QCoreApplication.translate
		Form.setWindowTitle(_translate("Form", "De novo assembly tool"))
		self.label.setText(_translate("Form", "Configuration files"))
		self.inputFileButton.setText(_translate("Form", "Select files"))
		self.createSamplesButton.setText(_translate("Form", "Create samples\nfrom reads\u2026"))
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
	import signal
	# Ctrl-C in the terminal ends GRACy even mid-batch, when the window refuses to close (#126).
	signal.signal(signal.SIGINT, signal.SIG_DFL)
	uiscale.apply_qt_scaling()   # before the QApplication: Qt reads it at start-up (#108)
	app = QtWidgets.QApplication(sys.argv)
	Form = QtWidgets.QWidget()
	installationDirectory = sys.argv[1]
	ui = Ui_Form()
	ui.setupUi(Form,installationDirectory)
	Form.show()
	sys.exit(app.exec_())

