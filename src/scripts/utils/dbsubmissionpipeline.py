"""The ENA submission pipeline, run without a window (#137, ADR-0007).

`submit_batch` submits a batch of read pairs to ENA; `submit_sample` submits one. They take the pairs
(paths of read 1 and read 2, gzipped, paired by the caller) and the **run settings** (`RunSettings`),
report progress through a `log` callable (default `print`), and `submit_batch` returns
`batch.SampleResult`s. The ENA submission window (`dbsubmissionQt.py`) is a thin layer over them;
the smoke harness and scripts call them directly. Nothing here imports Qt.

The pipeline was moved here from the window's `submitSamples` without changing its logic (#137). It
works in the **batch folder** (`settings.batch_dir`, the window's output folder since #163), which it
makes, changes into and gives back: the XMLs, receipts, manifests, logs, `accessionNumbersTable.txt`
and `batch_summary.txt` all go there, as the record of what was sent to ENA and what it answered. A
folder that already holds a submission's records is refused (`check_inputs`): they can't be made
again. webin-cli reads the FASTQs from `settings.input_dir` (`-inputDir`). The ENA password is a run setting that never shows in the
settings' repr, a log line or a file: the runner hides it as `<hidden>` (#50).

`accessionNumbersTable.txt` is kept up to date as the batch runs (#173): rewritten whole each time an
accession arrives (a sample's, before its upload; its run and experiment, when it finishes), through
a `.tmp` file `os.replace`d over it, so a stop or a kill leaves the last complete table. It lists the
samples started so far, in batch order. A new project's accession is in `projectReceipt` (the table
has no project column).
"""

import csv
import glob
import os
import re
import shutil
import sys
import time
import traceback
from collections import namedtuple
from dataclasses import dataclass, field

# GRACy's bundled conda bins must be on PATH before any tool runs (#33). See toolpath.py.
from toolpath import ensure_tool_path
# Tools run through the command runner (#50, ADR-0004): a failure raises and fails that sample.
from toolrunner import ToolRunner, ToolError, SampleLog, remove_files
from readpairs import get_prefix
import batch
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dbsubmission", "utils"))
import enasubmit
import enachecklist


@dataclass(frozen=True)
class RunSettings:
	"""How a batch is submitted: what the window's fields set (#137). The pairs are the batch's other input."""
	test_submission: bool       # ENA's test service: everything is discarded within 24 hours
	new_project: bool           # register a new project (study) from project_table first
	new_samples: bool           # register a new sample per pair from sample_table
	project_table: str
	sample_table: str
	reads_table: str
	username: str
	password: str = field(repr=False)   # never in repr() or str(): nothing may print it
	batch_dir: str              # the batch folder: the pipeline works here ("Output folder", #163)
	input_dir: str              # the folder the reads table's FASTQ names are in (webin-cli -inputDir)
	installation_directory: str


_XML_ENTITIES = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&apos;"}


def _xml(value):
	"""A table value as XML text or an attribute value (#348): `&`, `<`, `>` and both quotes as entities.
	Anything else is left as it is, so the XML of an ordinary table is unchanged."""
	return "".join(_XML_ENTITIES.get(ch, ch) for ch in value)


def _read_table(path):
	"""A table's rows as lists of values, read as a spreadsheet saves tab-delimited text (#348).

	The first line (the headings) is skipped and reading stops at the first blank row, as before. A cell
	in quotes, with its own quotes doubled, reads as typed; a line break or tab inside a cell becomes one
	space, so no value can break the XML or webin-cli's manifest. The file is read as UTF-8 (a byte-order
	mark ignored), or else as Windows-1252, which Excel on Windows writes."""
	with open(path, "rb") as fh:
		data = fh.read()
	try:
		text = data.decode("utf-8-sig")
	except UnicodeDecodeError:
		text = data.decode("cp1252", errors="replace")
	rows = []
	for row in list(csv.reader(text.splitlines(keepends=True), dialect="excel-tab"))[1:]:
		if not "".join(row).strip():
			break
		rows.append([re.sub(r"[\r\n\t]+", " ", value) for value in row])
	return rows


# A problem with the inputs, as the window's Warning dialog shows it: its text and detail text.
Problem = namedtuple("Problem", "text detail")


class SubmissionStopped(Exception):
	"""A failure before any sample was submitted (the submission template, or the new project): the
	batch stops, with no summary and no accession table. `text` and `detail` are the window's dialog."""

	def __init__(self, text, detail):
		super().__init__(text)
		self.text = text
		self.detail = detail


def check_inputs(pairs, settings):
	"""The checks made before a batch runs, in today's order; returns their problems (none: good to run)."""
	problems = []
	if not pairs:
		problems.append(Problem("No fastq files has been selected.",
		                        "You should select at least one paired end reads dataset to submit to ENA\n "))
	if settings.batch_dir.strip() == "":   # a blank entry: no folder chosen (#163, as #150)
		problems.append(Problem("An output folder should be selected.",
		                        "You should open the folder where all the produced output files will be saved"))
	else:
		held = _submission_records(settings.batch_dir)
		if held:   # a re-run would overwrite records ENA can't give again (#163)
			problems.append(Problem("This folder already holds an ENA submission's records.",
			                        "%s holds %s.\nChoose an empty folder, or move them first." % (settings.batch_dir, ", ".join(held))))
	if settings.project_table == "" and settings.new_project:
		problems.append(Problem("A valid project info table should be provided",
		                        "It seems like you chose to create a new project (aka study) on the ENA database. You should provide a table reporting the project information to do so (see manual) "))
	if settings.sample_table == "" and settings.new_samples:
		problems.append(Problem("A valid sample info table should be provided",
		                        "It seems like you chose to create a new sample for each dataset on the ENA database. You should provide a table reporting the samples information to do so (see manual) "))
	if settings.reads_table == "":
		problems.append(Problem("A valid reads info table should be provided",
		                        "You should provide a table with all the required read datasets information in order to submit them to ENA (see manual) "))
	if settings.username == "":
		problems.append(Problem("A valid ENA username was not provided",
		                        "You should insert your ENA username and password (see manual) "))
	if settings.password == "":
		problems.append(Problem("A valid ENA password was not provided",
		                        "You should insert your ENA username and password (see manual) "))
	refused = _table_problems(pairs, settings)
	if refused:   # #351, #349: every problem in every table, in one dialog, before anything is sent
		problems.append(Problem(TABLES_REFUSED, "\n".join(refused)))
	return problems


TABLES_REFUSED = "The tables need fixing: nothing was sent."

# Each table's columns as the manual names them, and which must be filled (#351). An extra column is
# allowed only if it is empty. The reads table's accessions aren't needed for what GRACy creates.
PROJECT_COLUMNS = ("alias", "name", "title", "description")
SAMPLE_COLUMNS = ("alias", "center", "title", "taxonID", "scientificName", "location", "hostCommonName",
                  "hostHealthState", "isolationSource", "sex", "hostScientificName", "collectorName",
                  "collectingInstitution", "isolate", "collectionDate")
SAMPLE_REQUIRED = (0, 1, 2, 3, 4)   # with the location and the date, checked against ENA's checklist (#349)
READS_COLUMNS = ("projectAccession", "sampleAccession", "sampleAlias", "instrument", "insertSize",
                 "librarySource", "librarySelection", "libraryStrategy", "fq1", "fq2")


def _table_problems(pairs, settings):
	"""What in the tables would stop the batch, or that ENA would refuse, for the samples selected (#351,
	#349): one line per problem, naming the table, the row (as a spreadsheet numbers it, the headings
	being row 1) and the sample. Rows for samples not selected aren't checked. A table not given, or not
	there, is left to the other checks and to the run."""
	names = []
	for pair in pairs:
		name = get_prefix(os.path.basename(pair[0]), gz=True)
		if name not in names:
			names.append(name)
	lines = []
	if settings.new_project and os.path.isfile(settings.project_table):
		rows = _read_table(settings.project_table)
		if not rows:
			lines.append("Project table: no row for the project.")
		else:
			lines += _row_problems("Project table, row 2", rows[0], PROJECT_COLUMNS, range(4))
	if settings.new_samples and os.path.isfile(settings.sample_table):
		for name, numbered in _rows_by_sample("Sample table", settings.sample_table, names, 0, lines):
			for number, row in numbered:
				where = "Sample table, row %d (%s)" % (number, name)
				if len(row) == len(SAMPLE_COLUMNS)-1:   # an older table, from before the date (#349)
					row = row+[""]
				lines += _row_problems(where, row, SAMPLE_COLUMNS, SAMPLE_REQUIRED)
				if len(row) >= len(SAMPLE_COLUMNS):
					lines += _checklist_problems(where, row)
	if os.path.isfile(settings.reads_table):
		required = [c for c in range(len(READS_COLUMNS))
		            if not (c == 0 and settings.new_project) and not (c == 1 and settings.new_samples)]
		for name, numbered in _rows_by_sample("Reads table", settings.reads_table, names, 2, lines):
			for number, row in numbered:
				where = "Reads table, row %d (%s)" % (number, name)
				lines += _row_problems(where, row, READS_COLUMNS, required)
				if len(row) < len(READS_COLUMNS):
					continue
				for column in (8, 9):
					fastq = row[column].strip()
					if fastq and not os.path.isfile(os.path.join(settings.input_dir, fastq)):
						lines.append('%s: %s "%s" isn\'t in the input folder %s.'
						             % (where, READS_COLUMNS[column], fastq, settings.input_dir))
	return lines


def _rows_by_sample(table, path, names, alias_column, lines):
	"""Yields (name, [(row number, row)]) for each selected sample with exactly one row in the table, in
	the order selected; a missing or repeated row is added to `lines` in its place, a repeat naming every
	row."""
	rows = {}
	for number, row in enumerate(_read_table(path), start=2):
		if len(row) > alias_column and row[alias_column] in names:
			rows.setdefault(row[alias_column], []).append((number, row))
	for name in names:
		numbered = rows.get(name, [])
		if not numbered:
			lines.append("%s: no row for sample %s." % (table, name))
		elif len(numbered) > 1:
			numbers = [str(n) for n, _ in numbered]
			lines.append("%s, rows %s and %s: %s for sample %s. Keep one."
			             % (table, ", ".join(numbers[:-1]), numbers[-1],
			                "both are" if len(numbers) == 2 else "all are", name))
		else:
			yield name, numbered


def _row_problems(where, row, columns, required):
	"""A row too short (nothing else is checked then: its cells may be out of place), a filled column past
	the table's, or an empty required cell."""
	if len(row) < len(columns):
		return ["%s: %d columns; the table has %d." % (where, len(row), len(columns))]
	lines = []
	extra = [c for c in range(len(columns), len(row)) if row[c].strip()]
	if extra:
		lines.append("%s: column %d isn't empty; the table has %d columns." % (where, extra[0]+1, len(columns)))
	for c in required:
		if not row[c].strip():
			lines.append("%s: no %s (column %d)." % (where, columns[c], c+1))
	return lines


def _checklist_problems(where, row):
	"""What ENA's default checklist would refuse in a sample row (#349): its collection date (column 15)
	and its country (column 6)."""
	lines = []
	date = row[14]
	if date == "":
		lines.append(where+': no collection date. Put it in column 15, or "not collected" if it isn\'t known.')
	elif not enachecklist.COLLECTION_DATE.fullmatch(date):
		lines.append(where+': collection date "%s" isn\'t a form ENA accepts. Write it as 2019-03-15, 2019-03 or '
		             '2019, with the column formatted as text in your spreadsheet.' % date)
	country = row[5]
	if country not in enachecklist.COUNTRIES:
		same = [c for c in enachecklist.COUNTRIES if c.lower() == country.lower()]
		lines.append(where+': country "%s" isn\'t on ENA\'s list of countries and seas (column 6).%s'
		             % (country, ' ENA spells it "%s".' % same[0] if same else ""))
	return lines


def _submission_records(folder):
	"""The names of an earlier submission's records in `folder` (its accession table, its receipts)."""
	return sorted(os.path.basename(p) for p in glob.glob(os.path.join(glob.escape(folder), "*"))
	              if os.path.basename(p) == "accessionNumbersTable.txt" or "Receipt" in os.path.basename(p))


def _create_new_project(projectFile, runner, settings):
	if not os.path.isfile(projectFile):
		raise ValueError("Project table not found: "+projectFile)
	projectInfoFields = (_read_table(projectFile) or [[""]])[0]   # its first row
	projectAlias = projectInfoFields[0]
	projectName = projectInfoFields[1]
	projectTitle = projectInfoFields[2]
	projectDescription = projectInfoFields[3]
	project_xml = open("project.xml","w",encoding="utf-8")
	project_xml.write("<PROJECT_SET>\n")
	project_xml.write("<PROJECT alias=\""+_xml(projectAlias)+"\">\n")
	project_xml.write("<NAME>"+_xml(projectName)+"</NAME>\n")
	project_xml.write("<TITLE>"+_xml(projectTitle)+"</TITLE>\n")
	project_xml.write("<DESCRIPTION>"+_xml(projectDescription)+"</DESCRIPTION>\n")
	project_xml.write("<SUBMISSION_PROJECT>\n<SEQUENCING_PROJECT></SEQUENCING_PROJECT>\n</SUBMISSION_PROJECT>\n<PROJECT_LINKS>\n<PROJECT_LINK>\n<XREF_LINK>\n<DB></DB>\n<ID></ID>\n</XREF_LINK>\n</PROJECT_LINK>\n</PROJECT_LINKS>\n</PROJECT>\n</PROJECT_SET>")
	project_xml.close()
	# curl exits 0 when ENA answers with an error page, so the receipt is checked for an accession.
	runner.run("curl", "-u", settings.username+":"+settings.password, "-F", "SUBMISSION=@submission.xml", "-F", "PROJECT=@project.xml", enasubmit.dropbox_url(settings.test_submission), stdout="projectReceipt")
	accession = enasubmit.receipt_accession("projectReceipt", ["PRJE"])
	if accession is None:
		raise ValueError("ENA's receipt has no project accession: see projectReceipt")
	return accession

def _create_new_sample(sampleName, runner, settings, sampleAccession):
	if not sampleName in sampleAccession:
		sampleAccession[sampleName] = ""
	for fields in _read_table(settings.sample_table):
		alias = fields[0]
		center = fields[1]
		title = fields[2]
		taxonID = fields[3]
		scientificName = fields[4]
		geographicLocation = fields[5]
		hostCommonName = fields[6]
		hostHealthState = fields[7]
		isolationSource = fields[8]
		sex = fields[9]
		hostScientificName = fields[10]
		collectorName = fields[11]
		collectingInstitution = fields[12]
		isolate = fields[13]
		collectionDate = fields[14]   # #349: mandatory at ENA; check_inputs has checked it

		if alias == sampleName:
			xmlfile = open(alias+"_sample.xml","w",encoding="utf-8")
			xmlfile.write("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<SAMPLE_SET>\n<SAMPLE alias=\""+_xml(alias)+"\" center_name=\""+_xml(center)+"\">\n")
			xmlfile.write("<TITLE>"+_xml(title)+"</TITLE>\n<SAMPLE_NAME>\n<TAXON_ID>"+_xml(taxonID)+"</TAXON_ID>\n<SCIENTIFIC_NAME>"+_xml(scientificName)+"</SCIENTIFIC_NAME>\n")
			xmlfile.write(" <COMMON_NAME></COMMON_NAME>\n</SAMPLE_NAME>\n<SAMPLE_ATTRIBUTES>\n<SAMPLE_ATTRIBUTE>\n")
			xmlfile.write(" <TAG>geographic location (country and/or sea)</TAG>\n<VALUE>"+_xml(geographicLocation)+"</VALUE>\n")
			xmlfile.write(" </SAMPLE_ATTRIBUTE>\n<SAMPLE_ATTRIBUTE>\n<TAG>host common name</TAG>\n<VALUE>"+_xml(hostCommonName)+"</VALUE>\n")
			xmlfile.write(" </SAMPLE_ATTRIBUTE>\n<SAMPLE_ATTRIBUTE>\n<TAG>host health state</TAG>\n<VALUE>"+_xml(hostHealthState)+"</VALUE>\n")
			xmlfile.write(" </SAMPLE_ATTRIBUTE>\n<SAMPLE_ATTRIBUTE>\n<TAG>isolation source host associated</TAG>\n<VALUE>"+_xml(isolationSource)+"</VALUE>\n</SAMPLE_ATTRIBUTE>\n<SAMPLE_ATTRIBUTE>\n")
			xmlfile.write("<TAG>host sex</TAG>\n<VALUE>"+_xml(sex)+"</VALUE>\n</SAMPLE_ATTRIBUTE>\n<SAMPLE_ATTRIBUTE>\n")
			xmlfile.write("<TAG>host scientific name</TAG>\n<VALUE>"+_xml(hostScientificName)+"</VALUE>\n</SAMPLE_ATTRIBUTE>\n<SAMPLE_ATTRIBUTE>\n")
			xmlfile.write("<TAG>collector name</TAG>\n<VALUE>"+_xml(collectorName)+"</VALUE>\n</SAMPLE_ATTRIBUTE>\n<SAMPLE_ATTRIBUTE>\n")
			xmlfile.write("<TAG>collecting institution</TAG>\n<VALUE>"+_xml(collectingInstitution)+"</VALUE>\n</SAMPLE_ATTRIBUTE>\n<SAMPLE_ATTRIBUTE>\n")
			xmlfile.write("<TAG>isolate</TAG>\n<VALUE>"+_xml(isolate)+"</VALUE>\n</SAMPLE_ATTRIBUTE>\n<SAMPLE_ATTRIBUTE>\n")
			xmlfile.write("<TAG>collection date</TAG>\n<VALUE>"+_xml(collectionDate)+"</VALUE>\n</SAMPLE_ATTRIBUTE>\n</SAMPLE_ATTRIBUTES>\n</SAMPLE>\n</SAMPLE_SET>\n")
			xmlfile.close()
			runner.run("curl", "-u", settings.username+":"+settings.password, "-F", "SUBMISSION=@submission.xml", "-F", "SAMPLE=@"+alias+"_sample.xml", enasubmit.dropbox_url(settings.test_submission), stdout=sampleName+"_sampleReceipt.txt")
			accession = enasubmit.receipt_accession(sampleName+"_sampleReceipt.txt", ["ERS", "SRS", "DRS"])
			if accession is None:
				raise ValueError("ENA's receipt has no sample accession for "+sampleName+": see "+sampleName+"_sampleReceipt.txt")
			return accession
	# Was print + exit(), which closed the app: now only this sample fails (ADR-0004).
	raise ValueError("Sample "+sampleName+" was not found in the sample table "+settings.sample_table)


def _submit_batch(pairs, settings, log, on_sample):
	"""The batch, in the batch folder (the current directory). Was the window's submitSamples."""
	installationDirectory = settings.installation_directory
	# This run's accessions only (they were the window's class attributes, so a later run showed an
	# earlier run's: #137 decision 6).
	sampleAccession = {}
	experimentAccession = {}
	runAccession = {}
	isTest = "Yes" if settings.test_submission else "No"

	createProject = "Yes" if settings.new_project else "No"
	createSample = "Yes" if settings.new_samples else "No"
	projectInfo = settings.project_table
	sampleInfo = settings.sample_table
	readsInfo = settings.reads_table
	username = settings.username
	password = settings.password   # a secret: the runner shows it as <hidden> in every log (#50)
	workingDirectory = os.getcwd()
	inputFolder = settings.input_dir
	log("isTest: "+str(isTest)+"\n"+"inputFolder: "+str(inputFolder)+"\nCreatePoject: "+str(createProject)+"\nCreateSample: "+str(createSample)+"\nProjectInfo: "+str(projectInfo)+"\nSampleInfo: "+str(sampleInfo)+"\nReadsInfo: "+str(readsInfo)+"\n\n")

	# Before the per-sample loop: the submission template and, if asked for, the project. Without
	# them nothing can be submitted, so a failure here stops the action (no sample is submitted).
	try:
		shutil.copyfile(installationDirectory+"src/scripts/dbsubmission/utils/submission.xml", "submission.xml")
	except OSError as exc:
		raise SubmissionStopped("The submission template could not be copied: nothing was submitted.", str(exc))

	if createProject=="Yes":
		log("Creating a new Project....\n")
		projectLog = open("project_logFile.txt","w")
		open("project_tools.log","w").close()
		try:
			runner = ToolRunner(installationDirectory, log=SampleLog(projectLog, "project_tools.log"), secrets=[password])
			projectAccessionNumber = _create_new_project(projectInfo, runner, settings)
		except Exception as exc:   # not KeyboardInterrupt / SystemExit
			projectLog.write("\nERROR creating the project:\n"+traceback.format_exc()+"\n")
			raise SubmissionStopped("The project could not be created: nothing was submitted.\n"+batch.short_reason(exc), "See project_logFile.txt and project_tools.log in "+workingDirectory)
		finally:
			projectLog.close()
		log("A project was created on ENA with the accession number: "+projectAccessionNumber+"\n\n")

	def processSample(sampleName, ctx):
		# All samples share the working folder, so the FAILED marker and the logs are named per sample.
		ctx.sample_dir = workingDirectory
		ctx.marker_name = sampleName+"_FAILED"
		remove_files(os.path.join(workingDirectory, ctx.marker_name))   # a re-run starts without the old marker
		logFile = open(sampleName+"_logFile.txt","w")
		ctx.files.append(logFile)
		ctx.logFile = logFile
		toolsLog = sampleName+"_tools.log"
		open(toolsLog,"w").close()
		runner = ToolRunner(installationDirectory, log=SampleLog(logFile, toolsLog), secrets=[password])

		#Create samples if needed
		if createSample == "Yes":
			ctx.stage = "sample registration"
			log("Creating a new sample for dataset "+sampleName+"....\n")
			sampleAccessionNumber = _create_new_sample(sampleName, runner, settings, sampleAccession)
			sampleAccession[sampleName] = sampleAccessionNumber   # kept, whatever happens next (#347)
			log("Sample created for dataset "+sampleName+" with accession number: "+sampleAccessionNumber+"\n")
			writeTable()   # registered at ENA: on disk at once (#173)
			# A pause for ENA to make the new sample visible before webin-cli checks the manifest's
			# SAMPLE. Not confirmed to be needed, and the smoke tests (no network) can't tell: remove it
			# only once a test submission with new samples shows it isn't (#165).
			time.sleep(3)

		#Grab reads information from readsInfo file
		ctx.stage = "reads submission"
		foundRecord = 0
		for fields in _read_table(readsInfo):
			projectAccessionField = fields[0]
			sampleAccessionField = fields[1]

			sampleAlias = fields[2]
			instrument = fields[3]
			insertSize = fields[4]
			librarySource = fields[5]
			librarySelection = fields[6]
			libraryStrategy = fields[7]
			fq1 = fields[8]
			fq2 = fields[9]

			if createProject == "Yes":
				projectAccessionField = projectAccessionNumber
			if createSample =="Yes":
				sampleAccessionField = sampleAccessionNumber

			if sampleAlias == sampleName:
				foundRecord = 1
				# Only from this sample's own row (#91: it was set on every row, so the last row won).
				sampleAccession[sampleName] = sampleAccessionField
				writeTable()   # on disk before the upload, the longest step (#173)

				manifest = open(sampleName+"_manifestFile.txt","w")
				manifest.write("INSTRUMENT\t"+instrument+"\nINSERT_SIZE\t"+insertSize+"\nLIBRARY_SOURCE\t"+librarySource+"\nLIBRARY_SELECTION\t"+librarySelection+"\n")
				manifest.write("STUDY\t"+projectAccessionField+"\nSAMPLE\t"+sampleAccessionField+"\nNAME\t"+sampleName+"\n")
				manifest.write("LIBRARY_STRATEGY\t"+libraryStrategy+"\nFASTQ\t"+fq1+"\nFASTQ\t"+fq2+"\n")
				manifest.close()

				log("Submitting reads for sample "+sampleName+"....\n")

				# webin-cli exits non-zero when validation or submission fails: the sample then FAILS
				# (before #50 the batch carried on and the accessions were left blank).
				# The manifest's FASTQ names are read from the input folder (-inputDir, #163: they were
				# symlinked into the batch folder). The receipt is named per sample (#163: one name for all).
				testFlag = ["-test"] if settings.test_submission else []
				fastqReceipt = sampleName+"_fastqReceipt.txt"
				try:
					runner.run("java", "-Xmx2048m", "-jar", installationDirectory+"src/scripts/dbsubmission/utils/webin-cli-4.2.0.jar", "-context", "reads", "-userName", username, "-password", password, "-manifest", sampleName+"_manifestFile.txt", "-inputDir", inputFolder, *testFlag, "-submit", stdout=fastqReceipt)
				except ToolError as exc:
					# webin-cli reports what went wrong on stdout, i.e. in the receipt: show it in the marker.
					exc.stderr_tail = (exc.stderr_tail+"\n--- "+fastqReceipt+" (webin-cli's output):\n"+enasubmit.receipt_tail(fastqReceipt, password)).strip("\n")
					raise
				enasubmit.clean_webin_receipt(fastqReceipt)
				run, experiment = enasubmit.webin_accessions(fastqReceipt)
				if run:
					runAccession[sampleName] = run
				if experiment:
					experimentAccession[sampleName] = experiment

				log("Fastq files submitted!\n")
				log("Run accession number: "+runAccession[sampleName]+"\n")
				log("Experiment accession number: "+experimentAccession[sampleName]+"\n")

		if foundRecord == 0:
			raise ValueError("Sample "+sampleName+" has no row in the reads table "+readsInfo)

	# A sample that fails after its registration keeps the accession ENA gave it in
	# accessionNumbersTable.txt (with no run/experiment), so its reads can be submitted again
	# with "New sample" = No. ENA test submissions are discarded within 24 hours anyway.
	started = []   # the samples begun so far, in batch order: the table's rows

	def writeTable():
		# The whole table, rewritten: a kill mid-write leaves the previous complete one (#173).
		table = os.path.join(workingDirectory, "accessionNumbersTable.txt")
		with open(table+".tmp", "w") as outfile:
			outfile.write("SampleAlias\tSampleAccession\tRunAccession\tExperimentAccession\n")
			for name in started:
				outfile.write(name+"\t"+sampleAccession.get(name,"")+"\t"+runAccession.get(name,"")+"\t"+experimentAccession.get(name,"")+"\n")
		os.replace(table+".tmp", table)

	results = []
	for dataset in pairs:
		# Every sample starts from the batch's folder, and one failed sample never stops the batch.
		os.chdir(workingDirectory)
		sampleName = get_prefix((dataset[0].split("/"))[-1], gz=True)
		if on_sample is not None: on_sample(dataset)
		if not sampleName in experimentAccession:
			experimentAccession[sampleName] = ""
		if not sampleName in runAccession:
			runAccession[sampleName] = ""
		ctx = batch.SampleContext(sampleName)
		started.append(sampleName)
		try:
			processSample(sampleName, ctx)
			results.append(batch.record_success(ctx))
		except Exception as exc:   # not KeyboardInterrupt / SystemExit: those still stop the run
			results.append(batch.record_failure(ctx, exc, traceback.format_exc()))
			log("\n\nSample "+ctx.name+" FAILED in stage "+ctx.stage+": "+batch.short_reason(exc)+"\n")
		finally:
			ctx.close()
			writeTable()   # finished, failed or stopped (a KeyboardInterrupt too): its accessions so far
	os.chdir(workingDirectory)
	if createProject == "Yes":
		log("The new project's accession number is in projectReceipt; the samples' are in accessionNumbersTable.txt.\n")

	summary = batch.format_summary(results)
	batch.write_summary(workingDirectory, results)
	print(summary)
	return results


def submit_batch(pairs, settings, log=print, on_sample=None):
	"""Submit every read pair in turn, in the order given; return one batch.SampleResult each
	(ADR-0004 decision 2). The pairs are as readpairs.pair_reads gives them (gz=True): each read 1 is
	named so that get_prefix gives its sample name.

	The inputs are checked first (check_inputs): with any problem, ValueError lists them all and
	nothing runs or is written. The submission template and, if asked for, the new project come
	before any sample: if either fails, SubmissionStopped is raised and no summary or accession table
	is written. A sample that fails gets a <sample>_FAILED marker and an ok=False result, and the batch
	moves on. accessionNumbersTable.txt is kept up to date as accessions arrive (#173); at the end
	batch_summary.txt is written. `on_sample(pair)`
	is called as each sample starts. The accessions are this run's only. Works in settings.batch_dir
	and gives the caller's working directory back.
	"""
	problems = check_inputs(pairs, settings)
	if problems:
		raise ValueError("\n".join(p.text for p in problems))
	ensure_tool_path(settings.installation_directory)
	os.makedirs(settings.batch_dir, exist_ok=True)
	here = os.getcwd()
	try:
		os.chdir(settings.batch_dir)
		return _submit_batch(pairs, settings, log, on_sample)
	finally:
		os.chdir(here)


def submit_sample(pair, settings, log=print):
	"""Submit one read pair: a batch of one, so its accession table and summary are written too.
	Raises SubmissionStopped as submit_batch does, and RuntimeError (with the batch summary's reason)
	if the sample fails."""
	result, = submit_batch([pair], settings, log)
	if not result.ok:
		raise RuntimeError("Sample %s FAILED in stage %s: %s" % (result.name, result.stage, result.reason))
	return result
