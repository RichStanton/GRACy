"""smoke_dbsubmission.py — end-to-end smoke test of the ENA-submission module (#70), before #50 migrates it.

NEVER CONTACTS ENA. Three layers keep it that way:
  - curl and webin-cli are recording stubs: a `curl` first on PATH, and a stand-in install tree
    (the real src/scripts symlinked in) whose src/conda/bin/java is a stub. Each call is recorded
    (password masked) and answered with a canned ENA-style reply holding fake accessions;
  - the password is a sentinel that must appear in no file under the run folder;
  - the run happens with no network (the .sh wrapper runs it under `unshare -rn`), and it refuses
    to start if a DNS lookup or a TCP connection succeeds.
stdin is empty: the module's receipt loop calls sys.stdin.read(1) (#90).

Drives the real dbsubmissionQt.py headless (shared driver: module_smoke.py) on two samples, with the
tables in tests/fixtures/dbsubmission/ and 250 read pairs per sample taken from testDataset/reads
(gzipped deterministically):
  sampleA  merlin_{1,2}.fastq      sampleB  merlinVar_{1,2}.fastq
in three modes, each in its own folder with a freshly loaded module:
  test      test submission Yes, new project Yes, new samples Yes  (wwwdev.ebi.ac.uk, webin -test -submit)
  live      test submission No,  new project Yes, new samples Yes  (www.ebi.ac.uk, webin -submit)
  existing  test submission Yes, new project No,  new samples No   (accessions from the reads table)

Fingerprinted per mode: every file the module writes in its working folder and the stubs' call log.
Sanity (fixed before the first real run): no module dialog; the expected files; the XMLs parse and
carry the table values; each manifest names its study, sample and FASTQ files (symlinks to the
inputs); accessionNumbersTable.txt holds the expected accessions; the calls are exactly the expected
ones (URL, -test flag, user, masked password); the sentinel is in no file.
Known bug #91 (found by this test): in `existing` mode every sample gets the reads table's last sample
accession in accessionNumbersTable.txt. That exact output is noted, not failed, and the golden pins it.

Since the command-runner migration (#50) the module runs curl and java from the install tree (both
stubbed there). It writes per-sample logs, `<sample>_FAILED` markers and batch_summary.txt (plus
project_logFile.txt / project_tools.log): these are listed but not fingerprinted (the golden predates
them), the summary is checked instead, and the one dialog must be the summary. --with-failing-sample
puts `broken` first (rows in run-time copies of the tables; FASTQs that don't exist): webin-cli rejects
it, so it must fail alone in stage "reads submission" with webin's ERROR lines in its marker, keep its
sample accession in the table, and leave the others matching the golden.
"""

import json
import os
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import module_smoke as ms  # noqa: E402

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
    # java -Xmx2048m -jar <jar> -context reads ... -manifest M [-test] -submit
    jar, manifest = _option(argv, "-jar"), _option(argv, "-manifest")
    if not jar or not os.path.isfile(jar):
        sys.stdout.write("Error: Unable to access jarfile %s\n" % jar)
        return 1
    if not manifest or not os.path.isfile(manifest):
        sys.stdout.write(webin_error("manifest file not found: %s" % manifest))
        return 3
    fastqs = [l.split("\t", 1)[1] for l in Path(manifest).read_text().splitlines() if l.startswith("FASTQ\t")]
    missing = [f for f in fastqs if not os.path.isfile(f)]
    if len(fastqs) != 2 or missing:
        sys.stdout.write(webin_error("FASTQ file(s) not found: %s" % ", ".join(missing or fastqs)))
        return 3
    names = [l.split("\t", 1)[1] for l in Path(manifest).read_text().splitlines() if l.startswith("NAME\t")]
    n = sample_number(names[0] if names else "")
    sys.stdout.write(webin_output(fastqs, [_count_reads_gz(f) for f in fastqs], n, "-test" in argv))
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
                      "-password", MASK, "-manifest", s + "_manifestFile.txt"] + (["-test"] if test else []) + ["-submit"])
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


def accession_table_status(text, mode):
    """(problems, note) for accessionNumbersTable.txt. Known bug #91: with existing samples (New sample =
    No) every sample gets the reads table's last row's sample accession; that exact output is noted, not
    failed (the golden pins it). Once fixed, the note says so and the golden needs re-recording."""
    expected = expected_accessions(mode)
    problems = check_accession_table(text, expected)
    if MODES[mode]["newSampleCombo"] == "Yes":
        return problems, ""
    last = read_table("reads.tsv")[-1][1]
    buggy = {s: (e[0], last) + e[2:] for s, e in expected.items()}
    if problems and not check_accession_table(text, buggy):
        return [], "known bug #91: every sample has the reads table's last sample accession (%s)" % last
    if not problems:
        return [], "#91 no longer reproduces (sample accessions are right): re-record the golden"
    return problems, ""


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


BROKEN = "broken"          # --with-failing-sample: listed first, its FASTQs don't exist
FAILED_STAGE, FAILED_TOOL = "reads submission", "java"
RUNNER_FILES = ("_logFile.txt", "_tools.log", "batch_summary.txt", "_FAILED")   # added by the runner (#50)


def expected_files(mode, failing=False):
    """Every file the working folder should hold (runner files included)."""
    m = MODES[mode]
    samples = ([BROKEN] if failing else []) + list(SAMPLES)
    files = {"submission.xml", "fastqReceipt", "accessionNumbersTable.txt", "batch_summary.txt"}
    files |= {s + x for s in samples for x in ("_manifestFile.txt", "_1.fastq.gz", "_2.fastq.gz",
                                                 "_logFile.txt", "_tools.log")}
    if failing:
        files.add(BROKEN + "_FAILED")
    if m["newProjectCombo"] == "Yes":
        files |= {"project.xml", "projectReceipt", "project_logFile.txt", "project_tools.log"}
    if m["newSampleCombo"] == "Yes":
        files |= {"sampleReceipt.txt"} | {s + "_sample.xml" for s in samples}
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
        elif "ERROR : " not in text:   # webin-cli reports on stdout (fastqReceipt): the marker must show it
            problems.append("%s: marker doesn't show webin-cli's ERROR lines" % s)
    for s in ok:
        if (work / (s + "_FAILED")).exists():
            problems.append("%s: has a FAILED marker" % s)
    return problems


def write_failing_tables(folder):
    """samples.tsv and reads.tsv with a `broken` row first (sampleA's values; its reads table row names
    FASTQs that don't exist, so webin-cli rejects it). sampleB stays last, as #91's output depends on it."""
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
    and webin-cli jar) and stubs src/conda/bin/java and src/conda/bin/curl."""
    root = Path(root)
    (root / "src").mkdir(parents=True, exist_ok=True)
    os.symlink(str(REPO / "src" / "scripts"), str(root / "src" / "scripts"))
    write_stub(root / "src" / "conda" / "bin" / "java", "java")
    write_stub(root / "src" / "conda" / "bin" / "curl", "curl")   # the runner's curl (#50)
    return root


def run_mode(mode_dir, mode, failing=False):
    mode_dir = Path(mode_dir).resolve()
    mode_dir.mkdir(parents=True, exist_ok=True)
    pairs = prepare_inputs(mode_dir / "inputs")
    samples_table, reads_table = FIXTURES / "samples.tsv", FIXTURES / "reads.tsv"
    if failing:
        samples_table, reads_table = write_failing_tables(mode_dir / "tables")
        pairs.insert(0, tuple(str(mode_dir / "inputs" / ("%s_%d.fastq.gz" % (BROKEN, m))) for m in (1, 2)))
    install = make_install_tree(mode_dir / "install")
    write_stub(mode_dir / "stubs" / "curl", "curl")
    work = mode_dir / "work"
    work.mkdir()
    calls = mode_dir / "calls.log"
    calls.write_text("")

    mod = ms.load_module("dbsubmission/dbsubmissionQt.py")
    app, ui, shown = ms.make_widget(mod)            # setupUi puts the conda bins first on PATH ...
    mod.installationDirectory = str(install) + "/"
    saved = {k: os.environ.get(k) for k in ("PATH", CALLS_ENV)}
    os.environ["PATH"] = str(mode_dir / "stubs") + os.pathsep + os.environ["PATH"]   # ... so the stub goes first after
    os.environ[CALLS_ENV] = str(calls)
    assert shutil.which("curl") == str(mode_dir / "stubs" / "curl"), shutil.which("curl")

    ui.onlyfiles = pairs
    ui.ifolder = str(mode_dir / "inputs")
    ui.selectedFilesArea.setPlainText("\n".join(([BROKEN] if failing else []) + list(SAMPLES)))
    ui.projectInfoEntry.setText(str(FIXTURES / "project.tsv"))
    ui.sampleInfoEntry.setText(str(samples_table))
    ui.readsInfoEntry.setText(str(reads_table))
    ui.usernameEntry.setText(USERNAME)
    ui.passwordEntry.setText(SENTINEL)
    for combo, value in MODES[mode].items():
        getattr(ui, combo).setCurrentText(value)
        assert getattr(ui, combo).currentText() == value, combo

    stdin, sys.stdin = sys.stdin, io.StringIO("")   # the receipt loop reads stdin (#90)
    started = time.time()
    exited = None
    try:
        with ms.chdir(work):
            ui.submitSamples()
    except SystemExit as e:
        exited = "the module called exit(%s)" % (e.code,)
    finally:
        sys.stdin = stdin
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    app.processEvents()
    print("%-8s : submission ran in %.0f s" % (mode, time.time() - started), flush=True)
    # Since #50 the one dialog is the end-of-batch summary.
    want = "%d of %d samples completed." % (len(SAMPLES), len(SAMPLES) + (1 if failing else 0))
    problems = ["module dialog: %s" % t for t in shown if not t.startswith(want + "\n")]
    if len([t for t in shown if t.startswith(want + "\n")]) != 1:
        problems.append("expected one summary dialog starting %r, got %r" % (want, shown))
    return mode_dir, problems + ([exited] if exited else [])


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
        for mate in (1, 2):
            link = work / ("%s_%d.fastq.gz" % (s, mate))
            target = mode_dir / "inputs" / link.name
            if not link.is_symlink() or Path(os.path.realpath(str(link))) != target.resolve():
                problems.append("%s is not a symlink to %s" % (link.name, target))
    table = work / "accessionNumbersTable.txt"
    lines = table.read_text().splitlines(True) if table.is_file() else []
    if failing:
        # A sample that failed after registration keeps its sample accession, with no run/experiment.
        row = [l.rstrip("\n").split("\t") for l in lines if l.startswith(BROKEN + "\t")]
        if len(row) != 1 or not row[0][1] or row[0][2:] != ["", ""]:
            problems.append("%s's accession table row is %s, expected its sample accession and no run/experiment" % (BROKEN, row))
        lines = [l for l in lines if not l.startswith(BROKEN + "\t")]
    table_problems, note = accession_table_status("".join(lines), mode)
    problems += table_problems
    calls = [[ms.normalise(a, [mode_dir]) for a in c] for c in read_calls(mode_dir / "calls.log")]
    calls, broken_calls = split_calls(calls)
    problems += check_calls(calls, mode)
    if failing:
        want = (2 if MODES[mode]["newSampleCombo"] == "Yes" else 1)
        if len(broken_calls) != want:
            problems.append("%d calls for %s, expected %d" % (len(broken_calls), BROKEN, want))
    return problems, [note] if note else []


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


def run_all(base, failing=False):
    dirs, problems = {}, {}
    for mode in MODES:
        dirs[mode], problems[mode] = run_mode(Path(base) / mode, mode, failing)
    return dirs, problems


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
    args = p.parse_args(argv)
    failing = args.with_failing_sample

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
        base = (args.run_dir.resolve() if args.run_dir else
                Path(tempfile.mkdtemp(prefix="smoke_dbsubmission_%s_" % time.strftime("%Y%m%d_%H%M%S"),
                                      dir=str(REPO / "tests" / "_results"))))
        base.mkdir(parents=True, exist_ok=True)
        print("run dir   : %s" % base, flush=True)
        runs = [run_all(base / ("run%d" % i), failing) for i in range(1, 3 if args.twice else 2)]

    status = 0
    dirs, run_problems = runs[0]
    for mode in MODES:
        found, notes = check_mode(dirs[mode], mode, failing)
        problems = run_problems[mode] + found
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
