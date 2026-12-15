"""smoke_dbsubmission.py — end-to-end smoke test of the ENA-submission module (#70), before #50 migrates it.

NEVER CONTACTS ENA. Three layers keep it that way:
  - curl and webin-cli are recording stubs: a `curl` first on PATH, and a stand-in install tree
    (the real src/scripts symlinked in) whose src/condaCurrent/bin/java is a stub. Each call is recorded
    (password masked) and answered with a canned ENA-style reply holding fake accessions;
  - the password is a sentinel that must appear in no file under the run folder;
  - the run happens with no network (the .sh wrapper runs it under `unshare -rn`), and it refuses
    to start if a DNS lookup or a TCP connection succeeds.
stdin is empty: the module's receipt loop calls sys.stdin.read(1) (#90).

Calls the real pipeline, dbsubmissionpipeline.submit_batch (#137; before, it drove dbsubmissionQt.py
through module_smoke.py), with no window, on two samples, with the
tables in tests/fixtures/dbsubmission/ and 250 read pairs per sample taken from testDataset/reads
(gzipped deterministically):
  sampleA  merlin_{1,2}.fastq      sampleB  merlinVar_{1,2}.fastq
in three modes, each in its own folder with a freshly loaded module:
  test      test submission Yes, new project Yes, new samples Yes  (wwwdev.ebi.ac.uk, webin -test -submit)
  live      test submission No,  new project Yes, new samples Yes  (www.ebi.ac.uk, webin -submit)
  existing  test submission Yes, new project No,  new samples No   (accessions from the reads table)

Fingerprinted per mode: every file the module writes in its working folder and the stubs' call log.
Sanity (fixed before the first real run): every sample completes (no stop); the expected files; the XMLs parse and
carry the table values; each manifest names its study, sample and FASTQ files; accessionNumbersTable.txt
holds the expected accessions; the calls are exactly the expected ones (URL, -test flag, user, masked
password); the sentinel is in no file.
#163: the working folder is the output folder, which the pipeline makes (`work/`, not made beforehand);
the batch runs from a `start/` folder (the folder GRACy was started from), which must stay empty.
webin-cli reads the FASTQs from the input folder (-inputDir; the stub looks them up there), so the
working folder holds no FASTQ links; each sample's receipts are its own (<sample>_sampleReceipt.txt,
<sample>_fastqReceipt.txt; before, one name for all, which kept only the last sample's).
#91 (found by this test, fixed): in `existing` mode every sample got the reads table's last sample
accession in accessionNumbersTable.txt; the table must now hold each sample's own (golden re-recorded).

Since the command-runner migration (#50) the module runs curl and java from the install tree (both
stubbed there). It writes per-sample logs, `<sample>_FAILED` markers and batch_summary.txt (plus
project_logFile.txt / project_tools.log): these are listed but not fingerprinted (the golden predates
them), the summary is checked instead, with the batch's results (the window's one dialog). --with-failing-sample
puts `broken` first (rows in run-time copies of the tables; FASTQs that are there, so the tables check
passes them, but empty, #351): webin-cli rejects it, so it must fail alone in stage "reads submission" with webin's ERROR lines in its marker, keep its
sample accession in the table, and leave the others matching the golden.

--awkward-tables (#348) runs every mode with run-time copies of the three tables as a spreadsheet saves
them in Windows-1252, as Excel on Windows does: values with `&`, `<`, `>`, both quotes, accented letters
and a line break inside a cell, so quoted. Each XML must parse and carry the values as typed (the line
break as one space), each manifest its instrument, and every sample complete. The files differ from the
golden by design, so it isn't compared (no --golden or --record).

--bad-tables (#351) runs every mode through the window with run-time copies of the sample and reads
tables that must be refused before anything is sent: sampleA's collection date and instrument empty,
sampleB's reads row gone. The window's Warning must list exactly those problems (BAD_TABLE_LINES), with
no curl or webin-cli call and no output folder made. Nothing is sent, so there is nothing to compare
with the golden.

--via-window (with --with-failing-sample) runs each mode's batch through the real ENA submission window
instead, offscreen, on its worker thread (#142): the mode's three dropdowns set, the tables, username
and password entered, the output folder chosen through its folder dialog, Submit pressed from the
start folder, and Qt's event loop run until the
end-of-batch dialog, which must say 2 of 3 as a warning, while a timer on the GUI thread kept ticking.
The sentinel password must also be in nothing the window showed: no terminal output, no dialog text.
"""

import json
import os
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import module_smoke as ms  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src" / "scripts" / "utils"))
import toolrunner  # noqa: E402

REPO = ms.REPO
FIXTURES = REPO / "tests" / "fixtures" / "dbsubmission"
SAMPLES = ("sampleA", "sampleB")
SOURCE = {"sampleA": "merlin", "sampleB": "merlinVar"}
READ_PAIRS = 250
USERNAME = "Webin-00000"
SENTINEL = "smokeSentinel-70-NOT-A-PASSWORD-q8Zr"
MASK = "<PASSWORD>"
TEST_URL = "https://wwwdev.ebi.ac.uk/ena/submit/drop-box/submit/"
LIVE_URL = "https://www.ebi.ac.uk/ena/submit/drop-box/submit/"
FAKE_PROJECT = "PRJEB99001"
CALLS_ENV = "SMOKE_DBSUBMISSION_CALLS"
TYPED = None    # --awkward-tables: {table: rows as GRACy should read them} (#348)

MODES = {
    "test": {"testSubmissionCombo": "Yes", "newProjectCombo": "Yes", "newSampleCombo": "Yes"},
    "live": {"testSubmissionCombo": "No", "newProjectCombo": "Yes", "newSampleCombo": "Yes"},
    "existing": {"testSubmissionCombo": "Yes", "newProjectCombo": "No", "newSampleCombo": "No"},
}


def fake_accession(prefix, n):
    return "%s%07d" % (prefix, 9000000 + n)


def sample_number(name):
    """The stubs number accessions by sample name, not call order, so an extra (failing) sample
    can't shift the others': sampleA 1, sampleB 2, anything else 99."""
    return SAMPLES.index(name) + 1 if name in SAMPLES else 99


def read_table(name):
    if TYPED is not None:   # --awkward-tables: the values as typed (#348)
        return TYPED[name]
    rows = [l.split("\t") for l in (FIXTURES / name).read_text().splitlines() if l.strip()]
    return rows[1:]


def expected_accessions(mode):
    """{sample: (study, sample accession, run, experiment)} a correct run of `mode` ends with."""
    m = MODES[mode]
    reads = {r[2]: r for r in read_table("reads.tsv")}
    out = {}
    for n, s in enumerate(SAMPLES, 1):
        study = FAKE_PROJECT if m["newProjectCombo"] == "Yes" else reads[s][0]
        sample = fake_accession("ERS", n) if m["newSampleCombo"] == "Yes" else reads[s][1]
        out[s] = (study, sample, fake_accession("ERR", n), fake_accession("ERX", n))
    return out


# --- The stubs' replies (canned, ENA-shaped, fake accessions) ------------------------------------
RECEIPT_DATE = "2026-01-01T00:00:00.000Z"


def curl_receipt(kind, alias, accession, test):
    """The drop-box receipt for one PROJECT or SAMPLE submission."""
    if kind == "PROJECT":
        obj = '     <PROJECT accession="%s" alias="%s" status="PRIVATE" holdUntilDate="2028-01-01Z"/>\n' % (accession, alias)
    else:
        obj = ('     <SAMPLE accession="%s" alias="%s" status="PRIVATE">\n'
               '          <EXT_ID accession="SAMEA%s" type="biosample"/>\n'
               '     </SAMPLE>\n' % (accession, alias, accession[3:]))
    info = ("          <INFO>This submission is a TEST submission and will be discarded within 24 hours</INFO>\n"
            if test else "")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<?xml-stylesheet type="text/xsl" href="receipt.xsl"?>\n'
            '<RECEIPT receiptDate="%s" submissionFile="submission.xml" success="true">\n'
            '%s'
            '     <SUBMISSION accession="ERA%s" alias="SUBMISSION-smoke"/>\n'
            '     <MESSAGES>\n%s     </MESSAGES>\n'
            '     <ACTIONS>ADD</ACTIONS>\n'
            '</RECEIPT>\n' % (RECEIPT_DATE, obj, accession[3:], info))


def curl_error(message):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<RECEIPT success="false">\n'
            '     <MESSAGES>\n          <ERROR>%s</ERROR>\n     </MESSAGES>\n</RECEIPT>\n' % message)


def webin_output(fastqs, counts, n, test):
    """webin-cli's console output for a successful reads submission (number n in the run)."""
    lines = ["INFO : Your application version is 4.2.0", ""]
    lines += ["INFO : Processed %d read(s) from %s" % (c, f) for f, c in zip(fastqs, counts)]
    lines += ["", "INFO : Submission(s) validated successfully."]
    lead = ("INFO : This was a TEST submission and no data was submitted. "
            if test else "INFO : The submission has been completed successfully. ")
    lines += [lead + "The following experiment accession was assigned to the submission: " + fake_accession("ERX", n),
              lead + "The following run accession was assigned to the submission: " + fake_accession("ERR", n)]
    return "\n".join(lines) + "\n"


def webin_error(message):
    return "INFO : Your application version is 4.2.0\n\nERROR : %s\nERROR : The submission has failed.\n" % message


# --- Call records ----------------------------------------------------------------------------------
def record_line(tool, argv):
    """One call as a JSON list, the password masked before anything is written."""
    return json.dumps([tool] + [a.replace(SENTINEL, MASK) for a in argv])


def parse_record(line):
    return json.loads(line)


def read_calls(path):
    path = Path(path)
    return [parse_record(l) for l in path.read_text().splitlines() if l.strip()] if path.is_file() else []


def _option(argv, name):
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else None


def _count_reads_gz(path):
    import gzip
    with gzip.open(str(path), "rt") as fh:
        return sum(1 for _ in fh) // 4


def stub_main(tool, argv):
    """Entry point of the stub scripts: record the call, then answer like curl / webin-cli would."""
    log = os.environ.get(CALLS_ENV)
    if not log:
        sys.stderr.write("smoke stub %s: %s not set\n" % (tool, CALLS_ENV))
        return 2
    with open(log, "a") as fh:
        fh.write(record_line(tool, argv) + "\n")
    if tool == "curl":
        forms = [argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "-F"]
        url = argv[-1]
        payload = [f for f in forms if not f.startswith("SUBMISSION=")]
        if not payload or "=@" not in payload[0]:
            sys.stdout.write(curl_error("no PROJECT or SAMPLE form"))
            return 0
        kind, path = payload[0].split("=@", 1)
        missing = [p for p in ["submission.xml", path] if not os.path.isfile(p)]
        if missing:
            sys.stdout.write(curl_error("file not found: " + ", ".join(missing)))
            return 0
        import xml.etree.ElementTree as ET
        root = ET.parse(path).getroot()
        alias = root.find(kind).get("alias")
        accession = FAKE_PROJECT if kind == "PROJECT" else fake_accession("ERS", sample_number(alias))
        sys.stdout.write(curl_receipt(kind, alias, accession, url == TEST_URL))
        return 0
    # java -Xmx2048m -jar <jar> -context reads ... -manifest M -inputDir D [-test] -submit
    jar, manifest = _option(argv, "-jar"), _option(argv, "-manifest")
    input_dir = _option(argv, "-inputDir") or "."   # webin-cli reads the manifest's files from here (#163)
    if not jar or not os.path.isfile(jar):
        sys.stdout.write("Error: Unable to access jarfile %s\n" % jar)
        return 1
    if not manifest or not os.path.isfile(manifest):
        sys.stdout.write(webin_error("manifest file not found: %s" % manifest))
        return 3
    fastqs = [l.split("\t", 1)[1] for l in Path(manifest).read_text().splitlines() if l.startswith("FASTQ\t")]
    missing = [f for f in fastqs if not os.path.isfile(os.path.join(input_dir, f))]
    if len(fastqs) != 2 or missing:
        sys.stdout.write(webin_error("FASTQ file(s) not found: %s" % ", ".join(missing or fastqs)))
        return 3
    empty = [f for f in fastqs if os.path.getsize(os.path.join(input_dir, f)) == 0]
    if empty:   # as the real one does (#351: the failing sample's FASTQs are empty)
        sys.stdout.write(webin_error("Invalid submission file: %s. The file is empty." % ", ".join(empty)))
        return 3
    names = [l.split("\t", 1)[1] for l in Path(manifest).read_text().splitlines() if l.startswith("NAME\t")]
    n = sample_number(names[0] if names else "")
    sys.stdout.write(webin_output(fastqs, [_count_reads_gz(os.path.join(input_dir, f)) for f in fastqs], n,
                                  "-test" in argv))
    return 0


# --- Network refusal -------------------------------------------------------------------------------
def network_reachable(resolve=socket.getaddrinfo, connect=socket.create_connection):
    """What of the network answers ([] = nothing): a DNS lookup of ENA, a TCP connection by IP."""
    found = []
    try:
        resolve("www.ebi.ac.uk", 443)
        found.append("DNS resolves www.ebi.ac.uk")
    except OSError:
        pass
    try:
        connect(("1.1.1.1", 443), timeout=3).close()
        found.append("a TCP connection to 1.1.1.1:443 succeeds")
    except OSError:
        pass
    return found


# --- Sanity checks (pure) --------------------------------------------------------------------------
def files_containing(root, text):
    """Relative paths of files under root (symlinked folders not followed) that contain `text`."""
    root, needle, out = Path(root), text.encode("utf-8"), []
    for dirpath, _dirs, files in os.walk(str(root)):
        for f in files:
            p = Path(dirpath) / f
            try:
                if needle in p.read_bytes():
                    out.append(p.relative_to(root).as_posix())
            except OSError:
                pass
    return sorted(out)


def expected_calls(mode, run_placeholder=ms.RUN_PLACEHOLDER):
    m = MODES[mode]
    test = m["testSubmissionCombo"] == "Yes"
    url = TEST_URL if test else LIVE_URL
    user = USERNAME + ":" + MASK
    jar = run_placeholder + "/install/src/scripts/dbsubmission/utils/webin-cli-4.2.0.jar"
    calls = []
    if m["newProjectCombo"] == "Yes":
        calls.append(["curl", "-u", user, "-F", "SUBMISSION=@submission.xml", "-F", "PROJECT=@project.xml", url])
    for s in SAMPLES:
        if m["newSampleCombo"] == "Yes":
            calls.append(["curl", "-u", user, "-F", "SUBMISSION=@submission.xml", "-F", "SAMPLE=@%s_sample.xml" % s, url])
        calls.append(["java", "-Xmx2048m", "-jar", jar, "-context", "reads", "-userName", USERNAME,
                      "-password", MASK, "-manifest", s + "_manifestFile.txt", "-inputDir", run_placeholder + "/inputs"]
                     + (["-test"] if test else []) + ["-submit"])
    return calls


def check_calls(calls, mode):
    """The recorded calls (run folder already <RUN>) must be exactly the expected ones, in order."""
    want = expected_calls(mode)
    problems = []
    if len(calls) != len(want):
        problems.append("%d calls recorded, expected %d" % (len(calls), len(want)))
    for i, (got, exp) in enumerate(zip(calls, want), 1):
        if got != exp:
            problems.append("call %d: %s\n      expected %s" % (i, " ".join(got), " ".join(exp)))
    return problems


ACCESSION_HEADER = "SampleAlias\tSampleAccession\tRunAccession\tExperimentAccession"


def check_accession_table(text, expected):
    lines = text.splitlines()
    want = [ACCESSION_HEADER] + ["%s\t%s\t%s\t%s" % ((s,) + expected[s][1:]) for s in SAMPLES]
    if lines == want:
        return []
    return ["accessionNumbersTable.txt is %r, expected %r" % (lines, want)]


def check_manifest(text, sample, expected):
    study, sample_acc = expected[0], expected[1]
    rows = [l.split("\t", 1) for l in text.splitlines() if l.strip()]
    keys = [r[0] for r in rows]
    values = {r[0]: r[1] for r in rows if len(r) == 2}
    fastq = [r[1] for r in rows if r[0] == "FASTQ" and len(r) == 2]
    problems = []
    for key, want in (("STUDY", study), ("SAMPLE", sample_acc), ("NAME", sample)):
        if values.get(key) != want:
            problems.append("%s_manifestFile.txt: %s is %r, expected %r" % (sample, key, values.get(key), want))
    if fastq != [sample + "_1.fastq.gz", sample + "_2.fastq.gz"]:
        problems.append("%s_manifestFile.txt: FASTQ entries are %s" % (sample, fastq))
    for key in ("INSTRUMENT", "INSERT_SIZE", "LIBRARY_SOURCE", "LIBRARY_SELECTION", "LIBRARY_STRATEGY"):
        if key not in keys:
            problems.append("%s_manifestFile.txt: no %s" % (sample, key))
    return problems


BROKEN = "broken"          # --with-failing-sample: listed first, its FASTQs empty (#351)
FAILED_STAGE, FAILED_TOOL = "reads submission", "java"
RUNNER_FILES = ("_logFile.txt", "_tools.log", "batch_summary.txt", "_FAILED")   # added by the runner (#50)


def expected_files(mode, failing=False):
    """Every file the working folder should hold (runner files included)."""
    m = MODES[mode]
    samples = ([BROKEN] if failing else []) + list(SAMPLES)
    files = {"submission.xml", "accessionNumbersTable.txt", "batch_summary.txt"}
    files |= {s + x for s in samples for x in ("_manifestFile.txt", "_fastqReceipt.txt", "_logFile.txt",
                                                 "_tools.log")}
    if failing:
        files.add(BROKEN + "_FAILED")
    if m["newProjectCombo"] == "Yes":
        files |= {"project.xml", "projectReceipt", "project_logFile.txt", "project_tools.log"}
    if m["newSampleCombo"] == "Yes":
        files |= {s + x for s in samples for x in ("_sample.xml", "_sampleReceipt.txt")}
    return files


def fingerprinted(name, failing=False):
    """Runner files (the golden predates them; the summary is checked instead) and the failing
    sample's files are left out of the fingerprint."""
    return not name.endswith(RUNNER_FILES) and not (failing and name.startswith(BROKEN + "_"))


def check_batch(work, ok, failed):
    """batch_summary.txt counts the samples; each failed one has a marker naming the stage and tool;
    the others have none."""
    work, problems = Path(work), []
    summary = work / "batch_summary.txt"
    want = "%d of %d samples completed." % (len(ok), len(ok) + len(failed))
    first = summary.read_text().splitlines()[0] if summary.is_file() else "(no batch_summary.txt)"
    if first != want:
        problems.append("batch summary says %r, expected %r" % (first, want))
    for s in failed:
        marker = work / (s + "_FAILED")
        text = marker.read_text() if marker.is_file() else ""
        if not text:
            problems.append("%s: no FAILED marker" % s)
        elif "stage: %s" % FAILED_STAGE not in text or "tool: %s" % FAILED_TOOL not in text:
            problems.append("%s: marker doesn't name stage %r and tool %s" % (s, FAILED_STAGE, FAILED_TOOL))
        elif "ERROR : " not in text:   # webin-cli reports on stdout (its receipt): the marker must show it
            problems.append("%s: marker doesn't show webin-cli's ERROR lines" % s)
    for s in ok:
        if (work / (s + "_FAILED")).exists():
            problems.append("%s: has a FAILED marker" % s)
    return problems


def check_start_folder(start):
    """The folder GRACy was started from gets nothing: the output folder is chosen (#163)."""
    left = sorted(p.name for p in Path(start).iterdir()) if Path(start).is_dir() else []
    return ["the start folder holds %s: everything belongs in the output folder" % ", ".join(left)] if left else []


def write_failing_fastqs(folder):
    """The failing sample's two FASTQs, empty: there, so the tables check passes them (#351), but webin-cli
    rejects them, as it would a real empty file."""
    for m in (1, 2):
        (Path(folder) / ("%s_%d.fastq.gz" % (BROKEN, m))).write_bytes(b"")


def write_failing_tables(folder):
    """samples.tsv and reads.tsv with a `broken` row first (sampleA's values; its reads table row names
    its empty FASTQs, so webin-cli rejects it). sampleB stays last, as when #91 was found
    (every sample got the last row's accession)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for name, row in (("samples.tsv", lambda r: [BROKEN] + r[1:]),
                      ("reads.tsv", lambda r: r[:1] + ["ERS0000099", BROKEN] + r[3:8]
                       + [BROKEN + "_1.fastq.gz", BROKEN + "_2.fastq.gz"])):
        lines = (FIXTURES / name).read_text().splitlines()
        first = lines[1].split("\t")
        (folder / name).write_text("\n".join([lines[0], "\t".join(row(first))] + lines[1:]) + "\n")
        out.append(folder / name)
    return out


# --awkward-tables (#348): each change to a fixture value, as the user would type it in a spreadsheet.
AWKWARD = {
    "project.tsv": {0: {1: "GRACy smoke test: Smith & Jones <lab>", 2: 'HCMV genomes from the "smoke" test',
                        3: "Not a real study.\nIt never contacts ENA: caf\u00e9's 'quotes' & <brackets>"}},
    "samples.tsv": {0: {1: "GRACY-SMOKE & co", 2: 'HCMV Merlin reads ("smoke" test) & <more>',
                        11: "Ana M\u00fcller", 12: "H\u00f4pital\r\nNecker", 13: "Merlin 'A'"},
                    1: {2: "HCMV Merlin variant reads <\"smoke\">", 11: "Jos\u00e9 \"Pepe\" Garc\u00eda"}},
    "reads.tsv": {},
}


def write_awkward_tables(folder):
    """The three tables with AWKWARD's values, saved as Excel saves tab-delimited text on Windows
    (Windows-1252, a cell with a tab, quote or line break in quotes, its quotes doubled, CRLF). Sets
    TYPED to the rows GRACy should read: those values, with a line break as one space."""
    import csv
    import re
    global TYPED
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    TYPED, paths = {}, {}
    for name, changes in AWKWARD.items():
        lines = (FIXTURES / name).read_text().splitlines()
        header, rows = lines[0].split("\t"), [l.split("\t") for l in lines[1:] if l.strip()]
        for i, cells in changes.items():
            for column, value in cells.items():
                rows[i][column] = value
        with open(folder / name, "w", encoding="cp1252", newline="") as fh:
            csv.writer(fh, dialect="excel-tab").writerows([header] + rows)
        TYPED[name] = [[re.sub(r"[\r\n\t]+", " ", v) for v in row] for row in rows]
        paths[name] = folder / name
    return paths


# --bad-tables (#351): sampleA's collection date and instrument emptied, sampleB's reads row gone. What
# the window's dialog must list for each mode (`existing` registers no samples: no sample table check).
_DATE = ('Sample table, row 2 (sampleA): no collection date. Put it in column 15, or "not collected" if it '
         "isn't known.")
_READS = ["Reads table, row 2 (sampleA): no instrument (column 4).", "Reads table: no row for sample sampleB."]
TABLES_REFUSED = "The tables need fixing: nothing was sent."   # the pipeline's text, as the user sees it
BAD_TABLE_LINES = {"test": [_DATE] + _READS, "live": [_DATE] + _READS, "existing": _READS}


def write_bad_tables(folder):
    """samples.tsv and reads.tsv from the fixtures, with BAD_TABLE_LINES's problems."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for name, change in (("samples.tsv", lambda r: r[:14] + [""] if r[0] == "sampleA" else r),
                         ("reads.tsv", lambda r: (r[:3] + [""] + r[4:] if r[2] == "sampleA" else
                                                  None if r[2] == "sampleB" else r))):
        lines = (FIXTURES / name).read_text().splitlines()
        rows = [change(l.split("\t")) for l in lines[1:] if l.strip()]
        (folder / name).write_text("\n".join([lines[0]] + ["\t".join(r) for r in rows if r is not None]) + "\n")
        out.append(folder / name)
    return out


def check_refusal(window, mode, calls, work_made):
    """What a --bad-tables mode must show: the window refused the tables in its Warning, listing exactly
    BAD_TABLE_LINES[mode]; nothing was sent (no curl or webin-cli call) or made (no output folder); and
    the password was in nothing it showed. Returns problems."""
    problems = []
    dialog = window.get("dialog")
    if dialog is None or dialog[0] != "Warning" or dialog[2] != TABLES_REFUSED:
        problems.append("the window's dialog is %r, expected a Warning %r" % (dialog, TABLES_REFUSED))
    elif window.get("detail", "").splitlines() != BAD_TABLE_LINES[mode]:
        problems.append("the dialog lists %r, expected %r" % (window.get("detail", "").splitlines(), BAD_TABLE_LINES[mode]))
    if calls.strip():
        problems.append("something was sent: %d curl or webin-cli calls" % len(calls.strip().splitlines()))
    if work_made:
        problems.append("the output folder was made: the batch started")
    if SENTINEL in window.get("shown", ""):
        problems.append("the window showed the password (in its terminal output or a dialog)")
    return problems


def split_calls(calls):
    """(other samples' calls, the failing sample's calls)."""
    def mine(c):
        return any(BROKEN + "_" in a for a in c)
    return [c for c in calls if not mine(c)], [c for c in calls if mine(c)]


def check_xmls(work, mode):
    """project.xml / <sample>_sample.xml parse and carry the table's values."""
    import xml.etree.ElementTree as ET
    work, problems = Path(work), []
    if MODES[mode]["newProjectCombo"] == "Yes":
        alias, name, title, description = read_table("project.tsv")[0]
        try:
            p = ET.parse(str(work / "project.xml")).getroot().find("PROJECT")
            got = (p.get("alias"), p.findtext("NAME"), p.findtext("TITLE"), p.findtext("DESCRIPTION"))
            if got != (alias, name, title, description):
                problems.append("project.xml carries %s" % (got,))
        except (ET.ParseError, OSError, AttributeError) as e:
            problems.append("project.xml: %s" % e)
    if MODES[mode]["newSampleCombo"] == "Yes":
        for row in read_table("samples.tsv"):
            path = work / (row[0] + "_sample.xml")
            try:
                s = ET.parse(str(path)).getroot().find("SAMPLE")
                values = [s.get("alias"), s.get("center_name"), s.findtext("TITLE"),
                          s.findtext("SAMPLE_NAME/TAXON_ID"), s.findtext("SAMPLE_NAME/SCIENTIFIC_NAME")]
                values += [a.findtext("VALUE") for a in s.findall("SAMPLE_ATTRIBUTES/SAMPLE_ATTRIBUTE")]
                if values != row:
                    problems.append("%s carries %s, expected %s" % (path.name, values, row))
            except (ET.ParseError, OSError, AttributeError) as e:
                problems.append("%s: %s" % (path.name, e))
    return problems


# --- The run ---------------------------------------------------------------------------------------
import gzip  # noqa: E402
import io  # noqa: E402
import shutil  # noqa: E402
import time  # noqa: E402

READS = REPO / "testDataset" / "reads"


def prepare_inputs(folder):
    """<sample>_{1,2}.fastq.gz: the first READ_PAIRS pairs of each source, gzipped with mtime 0."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    pairs = []
    for s in SAMPLES:
        pair = []
        for mate in (1, 2):
            with open(str(READS / ("%s_%d.fastq" % (SOURCE[s], mate)))) as fh:
                text = "".join(next(fh) for _ in range(4 * READ_PAIRS))
            path = folder / ("%s_%d.fastq.gz" % (s, mate))
            buf = io.BytesIO()
            with gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0) as gz:   # 3.7: no compress(mtime=)
                gz.write(text.encode("ascii"))
            path.write_bytes(buf.getvalue())
            pair.append(str(path))
        pairs.append(tuple(pair))
    return pairs


STUB = "#!%s\nimport sys\nsys.path.insert(0, %r)\nimport smoke_dbsubmission as h\nsys.exit(h.stub_main(%r, sys.argv[1:]))\n"


def write_stub(path, tool):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(STUB % (sys.executable, str(Path(__file__).resolve().parent), tool))
    path.chmod(0o755)


def make_install_tree(root):
    """A stand-in installation directory: the real src/scripts (the module's submission.xml template
    and webin-cli jar) and stubs for java and curl, each in the env the runner runs it from (java in
    condaCurrent since #196, curl since #200)."""
    root = Path(root)
    (root / "src").mkdir(parents=True, exist_ok=True)
    os.symlink(str(REPO / "src" / "scripts"), str(root / "src" / "scripts"))
    for tool in ("java", "curl"):   # the runner's curl since #50
        write_stub(root / "src" / toolrunner.TOOLS[tool][0] / "bin" / tool, tool)
    return root


def run_mode(mode_dir, mode, failing=False, window=None, awkward=False, bad=False):
    """Run one mode's batch with the stubs, in its own folder. With `window`, a dict, the batch runs
    through the real window instead (#142), which fills it in (see _batch_through_window)."""
    mode_dir = Path(mode_dir).resolve()
    mode_dir.mkdir(parents=True, exist_ok=True)
    pairs = prepare_inputs(mode_dir / "inputs")
    project_table, samples_table, reads_table = FIXTURES / "project.tsv", FIXTURES / "samples.tsv", FIXTURES / "reads.tsv"
    if awkward:
        tables = write_awkward_tables(mode_dir / "tables")
        project_table, samples_table, reads_table = (tables[n] for n in ("project.tsv", "samples.tsv", "reads.tsv"))
    if bad:
        samples_table, reads_table = write_bad_tables(mode_dir / "tables")
    if failing:
        samples_table, reads_table = write_failing_tables(mode_dir / "tables")
        write_failing_fastqs(mode_dir / "inputs")
        pairs.insert(0, tuple(str(mode_dir / "inputs" / ("%s_%d.fastq.gz" % (BROKEN, m))) for m in (1, 2)))
    install = make_install_tree(mode_dir / "install")
    write_stub(mode_dir / "stubs" / "curl", "curl")
    work = mode_dir / "work"     # the output folder: the pipeline makes it (#163)
    start = mode_dir / "start"   # the folder GRACy was started from: it must get nothing (#163)
    start.mkdir()
    calls = mode_dir / "calls.log"
    calls.write_text("")

    # The pipeline, headless (#137): what the window passes, with no window.
    sys.path.insert(0, str(REPO / "src" / "scripts" / "utils"))
    import dbsubmissionpipeline
    m = MODES[mode]
    settings = dbsubmissionpipeline.RunSettings(
        test_submission=m["testSubmissionCombo"] == "Yes", new_project=m["newProjectCombo"] == "Yes",
        new_samples=m["newSampleCombo"] == "Yes", project_table=str(project_table),
        sample_table=str(samples_table), reads_table=str(reads_table), username=USERNAME, password=SENTINEL,
        batch_dir=str(work), input_dir=str(mode_dir / "inputs"), installation_directory=str(install) + "/")
    saved = {k: os.environ.get(k) for k in ("PATH", CALLS_ENV)}
    os.environ["PATH"] = str(mode_dir / "stubs") + os.pathsep + os.environ["PATH"]   # a bare curl is the stub too
    os.environ[CALLS_ENV] = str(calls)
    assert shutil.which("curl") == str(mode_dir / "stubs" / "curl"), shutil.which("curl")

    stdin, sys.stdin = sys.stdin, io.StringIO("")   # the receipt loop read stdin before #90
    here = os.getcwd()
    os.chdir(str(start))
    started = time.time()
    exited = None
    results = []
    try:
        if window is not None:
            _batch_through_window(pairs, m, settings, window)
        else:
            results = dbsubmissionpipeline.submit_batch(pairs, settings)
    except SystemExit as e:
        exited = "the module called exit(%s)" % (e.code,)
    except dbsubmissionpipeline.SubmissionStopped as e:
        exited = "the submission stopped: %s" % e.text
    finally:
        os.chdir(here)   # the harness's own paths (--golden) are relative to where it was started
        sys.stdin = stdin
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    print("%-8s : submission ran in %.0f s%s" % (mode, time.time() - started,
                                                 " (through the window)" if window is not None else ""), flush=True)
    if window is not None:   # the window's dialog is checked instead (check_window)
        return mode_dir, ([exited] if exited else [])
    # The batch's results, which the window shows as its end-of-batch dialog.
    problems = []
    want = (len(SAMPLES), len(SAMPLES) + (1 if failing else 0))
    got = (sum(r.ok for r in results), len(results))
    if got != want:
        problems.append("expected %d of %d samples completed, got %d of %d" % (want + got))
    return mode_dir, problems + ([exited] if exited else [])


# --- Through the window (#142): the batch on the window's worker thread --------------------------
WINDOW = REPO / "src" / "scripts" / "dbsubmission" / "dbsubmissionQt.py"
TICK_MS = 50          # a timer on the window's (GUI) thread ticks this often while the batch runs
MAX_FROZEN_S = 2.0    # the longest the window may go without a tick: it repaints and answers


def check_window(window):
    """What the window reported for a --with-failing-sample --via-window mode: its end-of-batch dialog
    says 2 of 3 completed, as a warning; its timer kept ticking; and nothing it showed (terminal output,
    dialog text) holds the password (#142). Returns problems."""
    problems = []
    dialog = window.get("dialog")
    if dialog is None:
        problems.append("the window showed no end-of-batch dialog")
    elif dialog[:2] != ["Warning", "ENA submission finished"] or "2 of 3 samples completed" not in dialog[2]:
        problems.append("the window's dialog is %r, expected a Warning 'ENA submission finished' saying "
                        "'2 of 3 samples completed'" % ([d.replace(SENTINEL, MASK) for d in dialog],))
    if window.get("max_gap", float("inf")) > MAX_FROZEN_S:
        problems.append("the window froze: its timer went %.1f s without a tick (at most %.1f s allowed; "
                        "%d ticks in all)" % (window.get("max_gap", float("inf")), MAX_FROZEN_S,
                                              window.get("ticks", 0)))
    if SENTINEL in window.get("shown", ""):
        problems.append("the window showed the password (in its terminal output or a dialog)")
    return problems


class _Tee(io.TextIOBase):
    """Writes through to `stream` and keeps a copy: what the window printed to the terminal."""

    def __init__(self, stream, copy):
        self._stream, self._copy = stream, copy

    def write(self, text):
        self._copy.append(text)
        return self._stream.write(text)

    def flush(self):
        self._stream.flush()


def _batch_through_window(pairs, combos, settings, window):
    """Run the batch as a user would: the pairs picked in the real window, its dropdowns set to
    `combos`, the tables, username and password entered, the batch folder chosen as the output folder
    through its folder dialog (#163), Submit pressed (from the start folder, run_mode's current one), and
    Qt's event loop running until the end-of-batch dialog. Fills `window` with that dialog (icon name,
    title, text), the output folder entry, how steadily the GUI thread ticked, and everything it showed
    (terminal output, every dialog's text and detail)."""
    import importlib.util
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("dbsubmissionQt", str(WINDOW))
    qt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(qt)
    box = qt.QMessageBox
    app = qt.QtWidgets.QApplication.instance() or qt.QtWidgets.QApplication([])
    icons = {box.Information: "Information", box.Warning: "Warning", box.Critical: "Critical"}
    window["dialog"] = None
    shown = []

    marks = []   # Submit pressed, the timer's ticks, the dialog: the gaps between them

    def record(msg):   # the first dialog ends the run, as clicking OK on it would end the user's wait
        window["dialog"] = [icons.get(msg.icon(), str(msg.icon())), msg.windowTitle(), msg.text()]
        window["detail"] = msg.detailedText()
        shown.extend([msg.text(), msg.detailedText()])
        marks.append(time.monotonic())
        app.quit()
        return 0
    box.exec_ = record

    form = qt.QtWidgets.QWidget()
    ui = qt.Ui_Form()
    ui.setupUi(form, settings.installation_directory)
    for name, text in sorted(combos.items()):
        combo = getattr(ui, name)
        combo.setCurrentText(text)
        if combo.currentText() != text:
            raise RuntimeError("the window's %s has no %r" % (name, text))
    for entry, text in ((ui.projectInfoEntry, settings.project_table), (ui.sampleInfoEntry, settings.sample_table),
                        (ui.readsInfoEntry, settings.reads_table), (ui.usernameEntry, settings.username),
                        (ui.passwordEntry, settings.password)):
        entry.setText(text)
    qt.QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: settings.batch_dir)
    ui.outputFolderButton.click()
    window["output_folder"] = ui.outputFolderEntry.text()
    ui.onlyfiles = list(pairs)          # what its file dialog does when the pairs are picked (the input
                                        # folder is worked out from them, #165)
    for a, _ in pairs:
        ui.selectedFilesArea.append(qt.get_prefix(os.path.basename(a), gz=True))
    form.show()

    timer = qt.QtCore.QTimer()
    timer.timeout.connect(lambda: marks.append(time.monotonic()))
    timer.start(TICK_MS)

    def submit():
        marks.append(time.monotonic())
        ui.pushButton_6.click()
    qt.QtCore.QTimer.singleShot(0, submit)
    out, err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = _Tee(out, shown), _Tee(err, shown)
    try:
        app.exec_()
    finally:
        sys.stdout, sys.stderr = out, err
    timer.stop()
    # Gaps from Submit to the dialog, not only between ticks: `existing` finishes within a tick or two,
    # which is no freeze (#142).
    window["ticks"] = max(len(marks) - 2, 0)
    window["max_gap"] = max((b - a for a, b in zip(marks, marks[1:])), default=float("inf"))
    window["shown"] = "".join(shown)


def check_mode(mode_dir, mode, failing=False):
    mode_dir = Path(mode_dir)
    work = mode_dir / "work"
    problems = []
    present = {p.name for p in work.iterdir()} if work.is_dir() else set()
    want_files = expected_files(mode, failing)
    if present != want_files:
        problems.append("files: missing %s, unexpected %s" % (sorted(want_files - present),
                                                              sorted(present - want_files)))
    problems += check_batch(work, list(SAMPLES), [BROKEN] if failing else [])
    problems += check_xmls(work, mode)
    expected = expected_accessions(mode)
    for s in SAMPLES:
        manifest = work / (s + "_manifestFile.txt")
        if manifest.is_file():
            problems += check_manifest(manifest.read_text(), s, expected[s])
            row = [r for r in read_table("reads.tsv") if r[2] == s]
            got = [l.split("\t", 1)[1] for l in manifest.read_text().splitlines() if l.startswith("INSTRUMENT\t")]
            if row and got != [row[0][3]]:
                problems.append("%s_manifestFile.txt: INSTRUMENT is %s, expected %r" % (s, got, row[0][3]))
    problems += check_start_folder(mode_dir / "start")
    table = work / "accessionNumbersTable.txt"
    lines = table.read_text().splitlines(True) if table.is_file() else []
    if failing:
        # A sample that failed after registration keeps its sample accession, with no run/experiment.
        row = [l.rstrip("\n").split("\t") for l in lines if l.startswith(BROKEN + "\t")]
        if len(row) != 1 or not row[0][1] or row[0][2:] != ["", ""]:
            problems.append("%s's accession table row is %s, expected its sample accession and no run/experiment" % (BROKEN, row))
        lines = [l for l in lines if not l.startswith(BROKEN + "\t")]
    problems += check_accession_table("".join(lines), expected)   # #91: existing samples too
    calls = [[ms.normalise(a, [mode_dir]) for a in c] for c in read_calls(mode_dir / "calls.log")]
    calls, broken_calls = split_calls(calls)
    problems += check_calls(calls, mode)
    if failing:
        want = (2 if MODES[mode]["newSampleCombo"] == "Yes" else 1)
        if len(broken_calls) != want:
            problems.append("%d calls for %s, expected %d" % (len(broken_calls), BROKEN, want))
    return problems, []


def fingerprints(mode_dirs, failing=False):
    """{"<mode>/<file>": sha256} over each mode's working folder and its call log, run folder as <RUN>.
    Runner files are left out; with the failing sample, so are its files, its table row and its calls."""
    drop = [r"^%s\t" % BROKEN, r"%s_" % BROKEN] if failing else []   # its table row; its calls
    fp = {}
    for mode, d in mode_dirs.items():
        d = Path(d)
        for rel, digest in ms.fingerprint_folder(d / "work", run_dirs=[d], drop=drop).items():
            if fingerprinted(rel, failing):
                fp["%s/%s" % (mode, rel)] = digest
        log = ms.normalise((d / "calls.log").read_text(), [d], drop=drop)
        import hashlib
        fp["%s/calls.log" % mode] = hashlib.sha256(log.encode("utf-8")).hexdigest()
    return fp


def run_all(base, failing=False, windows=None, awkward=False, bad=False):
    """Run every mode. With `windows`, a dict, each mode runs through the window; windows[mode] gets
    what it reported."""
    dirs, problems = {}, {}
    for mode in MODES:
        window = None
        if windows is not None:
            window = windows[mode] = {}
        dirs[mode], problems[mode] = run_mode(Path(base) / mode, mode, failing, window, awkward, bad)
    return dirs, problems


def report_refusals(dirs, windows):
    """--bad-tables: each mode's refusal (check_refusal), and the password in no file."""
    status = 0
    for mode in MODES:
        d = Path(dirs[mode])
        problems = check_refusal(windows[mode], mode, (d / "calls.log").read_text(), (d / "work").exists())
        print("%-8s : %s" % (mode, "refused, %d problems listed, nothing sent" % len(BAD_TABLE_LINES[mode])
                                   if not problems else "NOT REFUSED AS EXPECTED"))
        for line in problems:
            print("  - " + line)
        status |= bool(problems)
    leaks = files_containing(Path(dirs["test"]).parent, SENTINEL)
    print("password  : %s" % ("in no file" if not leaks else "LEAKED into %s" % ", ".join(leaks)))
    return 1 if status or leaks else 0


def main(argv=None):
    import argparse
    import tempfile
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--run-dir", type=Path, default=None, help="default: a fresh folder under tests/_results")
    p.add_argument("--twice", action="store_true", help="run twice (fresh folders) and require identical output")
    p.add_argument("--golden", type=Path, default=None, help="manifest to compare against")
    p.add_argument("--record", type=Path, default=None, help="write the manifest here (after the checks pass)")
    p.add_argument("--outputs", type=Path, default=None,
                   help="check an earlier run's folder (holding test/ live/ existing/) instead of running again")
    p.add_argument("--with-failing-sample", action="store_true",
                   help="put a sample webin-cli rejects first: it must fail alone, the others still match (#50)")
    p.add_argument("--via-window", action="store_true",
                   help="with --with-failing-sample: run each mode's batch through the real ENA submission "
                        "window, offscreen, and check its dialog, that it stayed responsive and that it showed "
                        "no password (#142)")
    p.add_argument("--awkward-tables", action="store_true",
                   help="tables as a spreadsheet saves them, with &, <, >, quotes, accents and a line break: "
                        "the XMLs must carry the values as typed (#348); not with --golden or --record")
    p.add_argument("--bad-tables", action="store_true",
                   help="tables with a missing date, an empty instrument and a missing row, through the window: "
                        "it must list every problem and send nothing (#351); not with the other modes")
    args = p.parse_args(argv)
    if args.bad_tables and (args.golden or args.record or args.outputs or args.with_failing_sample
                            or args.awkward_tables or args.via_window or args.twice):
        p.error("--bad-tables sends nothing, so there is nothing to compare: not with --golden, --record, "
                "--outputs, --twice, --with-failing-sample, --via-window or --awkward-tables")
    if args.awkward_tables and (args.golden or args.record or args.outputs or args.with_failing_sample):
        p.error("--awkward-tables differs from the golden by design: not with --golden, --record, --outputs "
                "or --with-failing-sample")
    if args.via_window and not args.with_failing_sample:
        p.error("--via-window checks the --with-failing-sample batch's dialog; give both")
    if args.via_window and args.outputs:
        p.error("--via-window runs the batch; it can't check --outputs from an earlier run")
    failing = args.with_failing_sample
    windows = {} if args.via_window or args.bad_tables else None

    if args.outputs:
        base = args.outputs.resolve()
        print("checking existing outputs: %s" % base)
        runs = [({m: base / m for m in MODES}, {m: [] for m in MODES})]
    else:
        reachable = network_reachable()
        if reachable:
            print("REFUSING TO RUN: the network is reachable (%s). Run through smoke_dbsubmission.sh, which "
                  "runs this under `unshare -rn`." % "; ".join(reachable))
            return 2
        print("network   : unreachable (as required)")
        (REPO / "tests" / "_results").mkdir(parents=True, exist_ok=True)  # absent in a fresh clone (gitignored)
        base = (args.run_dir.resolve() if args.run_dir else
                Path(tempfile.mkdtemp(prefix="smoke_dbsubmission_%s_" % time.strftime("%Y%m%d_%H%M%S"),
                                      dir=str(REPO / "tests" / "_results"))))
        base.mkdir(parents=True, exist_ok=True)
        print("run dir   : %s" % base, flush=True)
        runs = [run_all(base / ("run%d" % i), failing, windows, args.awkward_tables, args.bad_tables)
                for i in range(1, 3 if args.twice else 2)]
        if args.bad_tables:
            return report_refusals(runs[0][0], windows)

    status = 0
    dirs, run_problems = runs[0]
    for mode in MODES:
        found, notes = check_mode(dirs[mode], mode, failing)
        problems = run_problems[mode] + found
        if windows is not None:
            found = check_window(windows[mode])
            print("%-8s : window %s; GUI timer ticked %d times, longest gap %.2f s" % (
                mode, "ok (dialog '%s', 2 of 3, no password shown)" % windows[mode]["dialog"][1] if not found
                else "FAILED", windows[mode].get("ticks", 0), windows[mode].get("max_gap", float("inf"))))
            problems += found
        print("%-8s : %s" % (mode, "plausible" if not problems else "IMPLAUSIBLE"))
        for line in problems:
            print("  - " + line)
        for line in notes:
            print("  note: " + line)
        status |= bool(problems)
    for i, (d, _) in enumerate(runs, 1):
        root = Path(d["test"]).parent
        leaks = files_containing(root, SENTINEL)
        print("password  : %s" % ("in no file (run%d)" % i if not leaks else "LEAKED into %s" % ", ".join(leaks)))
        status |= bool(leaks)
    fp = fingerprints(dirs, failing)
    if len(runs) > 1:
        diffs = ms.compare(fp, fingerprints(runs[1][0], failing))
        print("determinism: %s" % ("identical across two runs" if not diffs else "DIFFERENT"))
        for line in diffs:
            print("  - " + line)
        status |= bool(diffs)
    if args.golden:
        diffs = ms.compare(ms.read_manifest(args.golden), fp)
        print("golden    : %s" % ("matches" if not diffs else "DIFFERS"))
        for line in diffs:
            print("  - " + line)
        status |= bool(diffs)
    if args.record:
        if status:
            print("not recording: checks failed")
        else:
            ms.write_manifest(args.record, fp)
            print("recorded  : %s" % args.record)
    print("\nmanifest:")
    for rel in sorted(fp):
        print("  %s  %s" % (fp[rel], rel))
    return status


if __name__ == "__main__":
    sys.exit(main())
