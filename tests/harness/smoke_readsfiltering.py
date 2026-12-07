"""smoke_readsfiltering.py — end-to-end smoke test of the reads-filtering module (#69), before #46.

Calls the headless pipeline, readsfilteringpipeline.filter_batch (#133, ADR-0007), with no window
and no Qt (before #133 it drove readsFilteringQt.py offscreen), with ALL FIVE steps on, on a two-sample batch (testDataset/reads/merlin_* and merlinVar_*):
  host-read removal  - against a bowtie2 index of a 10 kb Merlin window (100,001-110,000), built at
                       run time, so the step really removes reads
  renaming           - a recoding table built at run time: merlin -> sampleA, merlinVar -> sampleB
  adapter trimming   - trim_galore/cutadapt, adapters left empty (the GUI default: auto-detect)
  deduplication      - fastuniq
  Merlin alignment   - bowtie2 to Merlin, coverage, breadth, coverage plots
Threads pinned at 4.

Sanity (thresholds fixed before the first real run was examined): read counts never increase from
step to step; host removal removes 2-8% of reads; renaming applied; original reads cover >= 95% of
Merlin with >= 90% mapping. #76: the "original reads" rows describe the raw reads (aligned before host
removal), so the original reads mapping to Merlin exceed the filtered reads mapping by >= 90% of the
reads removed as host (the host is a Merlin window); the filtered-reads rows exist; and every
percentage is its own count over its own denominator (rounded to 2 decimals, #75).

Since the command-runner migration (#46) the module also writes <sample>_logFile.txt,
<sample>_tools.log and batch_summary.txt: none is fingerprinted (the golden predates them); the batch
summary is checked instead. --with-failing-sample puts a sample the input check rejects first (`broken`:
1,000 merlin pairs with one quality line cut short; #86, before which bowtie2 rejected it at its first
run): it must fail alone in stage "input check" (broken_FAILED, no reads, plots or summaryTable column), the summary must say 2 of 3, and sampleA
and sampleB must still match the golden.

--via-window (with --with-failing-sample) runs that batch through the real reads filtering window
instead, offscreen, on its worker thread (#138): the same settings set in its widgets, Run pressed, and
Qt's event loop run until the end-of-batch dialog, which must say 2 of 3 as a warning, while a timer on
the GUI thread kept ticking. It starts from a folder holding decoys of the kinds the pipeline used to
delete or move there (#144: `keep.bam`, `keep.sam`, `sampleA_notes.txt`, `coverage.txt`): every one must
still be there afterwards, byte-identical, and no `.scratch_readsfiltering_*` may be left in the output.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import module_smoke as ms  # noqa: E402

REPO = ms.REPO
SAMPLE_NAMES = ("sampleA", "sampleB")
HOST_REMOVED_MIN, HOST_REMOVED_MAX = 0.02, 0.08
MIN_BREADTH_PCT, MIN_MAPPING_PCT = 95.0, 90.0
MERLIN_LENGTH = 235646            # data/merlinReference/hcmv_genome.fasta
COUNT_ROWS = ("Original reads", "Number Reads after host reads removal",
              "Number Reads after adaptor trimming", "Number Reads after deduplication")
FILTERED = "reads after host reads removal and adaptor trimming"   # all steps are on (#76)
ORIGINAL_MAPPED = "Number Original reads mapping to Merlin"
FILTERED_MAPPED = "Number of %s mapping to Merlin" % FILTERED
# percentage row -> (count row, denominator row, or Merlin's length when None)
PERCENT_OF = {
    "Percentage Reads after host reads removal": ("Number Reads after host reads removal", "Original reads"),
    "Percentage Reads after adaptor trimming": ("Number Reads after adaptor trimming", "Original reads"),
    "Percentage Reads after deduplication": ("Number Reads after deduplication", "Original reads"),
    "Percentage Original reads mapping to Merlin": (ORIGINAL_MAPPED, "Original reads"),
    "Percentage of bases covered by original reads": ("Number of bases covered by original reads", None),
    "Percentage of %s mapping to Merlin" % FILTERED: (FILTERED_MAPPED, "Number Reads after adaptor trimming"),
    "Percentage of bases covered by %s" % FILTERED: ("Number of bases covered by %s" % FILTERED, None),
    "Percentage of deduplicated reads mapping to Merlin": ("Number of deduplicated reads mapping to Merlin",
                                                           "Number Reads after deduplication"),
    "Percentage of bases covered by deduplicated reads": ("Number of bases covered by deduplicated reads", None),
}


# --- Pure parts ---------------------------------------------------------------------------------
def read_summary(path):
    """summaryTable.txt -> {sample: {row: value}} (rows are statistics, columns samples)."""
    lines = [l.rstrip("\n").rstrip("\t").split("\t") for l in Path(path).read_text().splitlines() if l.strip()]
    samples = lines[0][1:]
    table = {s: {} for s in samples}
    for row in lines[1:]:
        for s, value in zip(samples, row[1:]):
            try:
                table[s][row[0]] = float(value)
            except ValueError:
                table[s][row[0]] = value
    return table


def check_summary(path, expected_samples):
    problems = []
    table = read_summary(path)
    if sorted(table) != sorted(expected_samples):
        return ["summary columns are %s; expected the renamed samples %s" % (sorted(table), sorted(expected_samples))]
    for s in expected_samples:
        t = table[s]
        counts = [t.get(r) for r in COUNT_ROWS]
        if any(not isinstance(c, float) for c in counts):
            problems.append("%s: missing read counts %s" % (s, counts))
            continue
        if any(b > a for a, b in zip(counts, counts[1:])):
            problems.append("%s: read counts increase from step to step: %s" % (s, counts))
        removed = 1 - counts[1] / counts[0] if counts[0] else 0
        if not HOST_REMOVED_MIN <= removed <= HOST_REMOVED_MAX:
            problems.append("%s: host removal removed %.1f%% of reads (expected %.0f-%.0f%%)"
                            % (s, 100 * removed, 100 * HOST_REMOVED_MIN, 100 * HOST_REMOVED_MAX))
        # Breadth is computed from the base count and Merlin's length, not read from the module's
        # "Percentage of bases covered" row (which was a fraction, e.g. 0.95, until #75).
        covered = t.get("Number of bases covered by original reads")
        breadth = 100.0 * covered / MERLIN_LENGTH if isinstance(covered, float) else None
        if breadth is None or breadth < MIN_BREADTH_PCT:
            problems.append("%s: original reads covered %s of Merlin's %d bases (%s; expected >= %.0f%%)"
                            % (s, covered, MERLIN_LENGTH, "%.1f%%" % breadth if breadth is not None else "?", MIN_BREADTH_PCT))
        mapping = t.get("Percentage Original reads mapping to Merlin")
        if not isinstance(mapping, float) or mapping < MIN_MAPPING_PCT:
            problems.append("%s: %s%% of original reads mapping to Merlin (expected >= %.0f%%)" % (s, mapping, MIN_MAPPING_PCT))
        missing = [r for r in [FILTERED_MAPPED] + list(PERCENT_OF) + [c for c, _ in PERCENT_OF.values()]
                   if not isinstance(t.get(r), float)]
        if missing:
            problems.append("%s: rows missing: %s" % (s, sorted(set(missing))))
            continue
        removed_reads = t["Original reads"] - t["Number Reads after host reads removal"]
        if t[ORIGINAL_MAPPED] - t[FILTERED_MAPPED] < 0.9 * removed_reads:
            problems.append("%s: the original reads mapping to Merlin (%d) don't include the %d reads removed as "
                            "host (filtered: %d), so they aren't the original reads"
                            % (s, t[ORIGINAL_MAPPED], removed_reads, t[FILTERED_MAPPED]))
        for row, (count, whole) in sorted(PERCENT_OF.items()):
            want = 100.0 * t[count] / (t[whole] if whole else MERLIN_LENGTH)
            if abs(t[row] - want) > 0.0051:
                problems.append("%s: %s = %s, but %s / %s = %.2f" % (s, row, t[row], count, whole or MERLIN_LENGTH, want))
    return problems


# --- Inputs (generated at run time, deterministically) -----------------------------------------
import time  # noqa: E402
import subprocess  # noqa: E402

READS = REPO / "testDataset" / "reads"
REFERENCE = REPO / "data" / "merlinReference" / "hcmv_genome.fasta"
HOST_START, HOST_END = 100001, 110000            # 1-based, inclusive: a 10 kb Merlin window
RENAMES = (("merlin", "sampleA"), ("merlinVar", "sampleB"))
THREADS = "4"


def write_host_fasta(folder):
    ref = "".join(l.strip() for l in REFERENCE.read_text().splitlines() if not l.startswith(">"))
    path = Path(folder) / "host.fasta"
    path.write_text(">host_window_%d_%d\n%s\n" % (HOST_START, HOST_END, ref[HOST_START - 1:HOST_END]))
    return path


def write_recoding_table(folder, failing=False):
    path = Path(folder) / "recoding.tsv"
    pairs = list(RENAMES) + ([(BROKEN, BROKEN)] if failing else [])
    path.write_text("".join("%s_1.fastq\t%s_1.fastq\n" % pair for pair in pairs))
    return path


# --- Per-sample failover (#46) -----------------------------------------------------------------
BROKEN = "broken"
BROKEN_READS, BROKEN_RECORD = 1000, 500     # pairs taken from merlin; record whose quality is cut
FAILED_STAGE = "input check"   # #86: caught before any tool reads the reads
FAILED_ERROR = ("error: FastqError: broken_1.fastq: record 501 has a quality line of length 140 "
                "but a sequence of length 150")


def write_broken_sample(folder):
    """broken_{1,2}.fastq: the first 1,000 merlin pairs with one quality line 10 characters short of
    its read. The input check rejects it before any tool reads it, so the sample fails in stage
    "input check" (#86; before, bowtie2 aborted on it at the original reads' Merlin alignment)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    pair = []
    for mate in (1, 2):
        with open(str(READS / ("merlin_%d.fastq" % mate))) as fh:
            lines = [next(fh).rstrip("\n") for _ in range(4 * BROKEN_READS)]
        q = 4 * BROKEN_RECORD + 3
        lines[q] = lines[q][:-10]
        path = folder / ("%s_%d.fastq" % (BROKEN, mate))
        path.write_text("\n".join(lines) + "\n")
        pair.append(path)
    return pair


def check_batch(out_dir, ok, failed):
    """Problems with the batch outcome: the summary's count, a FAILED marker naming the stage and the input check's message
    and no outputs for each failed sample, no marker for the others. [] if as expected."""
    out_dir = Path(out_dir)
    problems = []
    summary = out_dir / "batch_summary.txt"
    want = "%d of %d samples completed." % (len(ok), len(ok) + len(failed))
    first = summary.read_text().splitlines()[0] if summary.is_file() else "(no batch_summary.txt)"
    if first != want:
        problems.append("batch summary says %r, expected %r" % (first, want))
    for s in failed:
        marker = out_dir / (s + "_FAILED")
        text = marker.read_text() if marker.is_file() else ""
        if not text:
            problems.append("%s: no FAILED marker" % s)
        elif "stage: %s\n" % FAILED_STAGE not in text or FAILED_ERROR not in text:
            problems.append("%s: marker doesn't name stage %r and the input check's message (#86)" % (s, FAILED_STAGE))
        extra = sorted(q.name for q in out_dir.glob(s + "_*")
                       if not q.name.endswith(("_FAILED", "_logFile.txt", "_tools.log")))
        if extra:
            problems.append("%s: failed but has output files: %s" % (s, ", ".join(extra)))
    for s in ok:
        if (out_dir / (s + "_FAILED")).exists():
            problems.append("%s: has a FAILED marker" % s)
    return problems


def prepare_inputs(folder, failing=False):
    """Host bowtie2 index + recoding table in `folder`; returns (index .rev.1.bt2 path, table)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    host = write_host_fasta(folder)
    subprocess.run([str(REPO / "src" / "conda" / "bin" / "python"), str(REPO / "src" / "conda" / "bin" / "bowtie2-build"),
                    "-q", str(host), str(folder / "host")], check=True)
    return folder / "host.rev.1.bt2", write_recoding_table(folder, failing)


# --- The run ------------------------------------------------------------------------------------
def run_once(run_dir, failing=False, window=None):
    """Run the batch; return its output folder. With `window`, a dict, the batch runs through the
    real window instead (#138), which fills it in (see _batch_through_window)."""
    run_dir = Path(run_dir).resolve()
    index, table = prepare_inputs(run_dir / "inputs", failing)
    work, out = run_dir / "work", run_dir / "output"
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(REPO / "src" / "scripts" / "utils"))
    import readsfilteringpipeline
    pairs = [(str(READS / (s + "_1.fastq")), str(READS / (s + "_2.fastq"))) for s, _ in RENAMES]
    if failing:   # first, so the run also shows a failed sample doesn't leak into the next one
        # (through the window it runs where the window sorts it, #145)
        pairs.insert(0, tuple(str(p) for p in write_broken_sample(run_dir / "inputs")))
    # All five steps on, adapters left empty (auto-detect), as the window's run had them.
    settings = readsfilteringpipeline.RunSettings(
        threads=int(THREADS), batch_dir=str(out), host_removal=True, name_recoding=True, trimming=True,
        deduplication=True, merlin_alignment=True, installation_directory=str(REPO) + "/",
        scratch_dir=str(work), bowtie_index=str(index), recoding_file=str(table))
    started = time.time()
    if window is not None:
        write_decoys(work)   # Run is pressed from here: the folder GRACy was started from (#144)
        _batch_through_window(pairs, settings, window)
        print("reads filtering ran in %.0f s (through the window)" % (time.time() - started), flush=True)
        window["start_folder"] = check_start_folder(work, out)
        return out
    results = readsfilteringpipeline.filter_batch(pairs, settings)
    print("reads filtering ran in %.0f s" % (time.time() - started), flush=True)
    for r in results:
        print("sample %s: %s" % (r.name, "ok" if r.ok else "FAILED in stage %s" % r.stage))
    return out


# --- Through the window (#138): the batch on the window's worker thread --------------------------
WINDOW = REPO / "src" / "scripts" / "readsFiltering" / "readsFilteringQt.py"
TICK_MS = 50          # a timer on the window's (GUI) thread ticks this often while the batch runs
MAX_FROZEN_S = 2.0    # the longest the window may go without a tick: it repaints and answers


def check_window(window):
    """What the window reported for a --with-failing-sample --via-window run: its end-of-batch dialog
    says 2 of 3 completed, as a warning, and its timer kept ticking (#138). Returns problems."""
    problems = []
    dialog = window.get("dialog")
    if dialog is None:
        problems.append("the window showed no end-of-batch dialog")
    elif dialog[:2] != ["Warning", "Reads filtering finished"] or "2 of 3 samples completed" not in dialog[2]:
        problems.append("the window's dialog is %r, expected a Warning 'Reads filtering finished' saying "
                        "'2 of 3 samples completed'" % (dialog,))
    if window.get("max_gap", float("inf")) > MAX_FROZEN_S:
        problems.append("the window froze: its timer went %.1f s without a tick (at most %.1f s allowed; "
                        "%d ticks in all)" % (window.get("max_gap", float("inf")), MAX_FROZEN_S,
                                              window.get("ticks", 0)))
    problems += window.get("start_folder", [])
    return problems


# #144: what a user might keep in the folder GRACy is started from, of the kinds the pipeline used to
# delete (*.bam, *.sam, coverage.txt) or move into the output folder (<sample>*) when it worked there.
DECOYS = {
    "keep.bam": b"not really a BAM: the user's own file\n",
    "keep.sam": b"@HD\tVN:1.6\n",
    "sampleA_notes.txt": b"the user's notes on sampleA\n",
    "coverage.txt": b"the user's coverage table\n",
}
SCRATCH_PREFIX = ".scratch_readsfiltering_"


def write_decoys(folder):
    for name, data in DECOYS.items():
        (Path(folder) / name).write_bytes(data)


def check_start_folder(start, out):
    """Problems if a decoy in `start` was deleted, moved into `out` or changed, or if a scratch folder
    was left in `out` (#144)."""
    start, out = Path(start), Path(out)
    problems = []
    for name, data in sorted(DECOYS.items()):
        here = start / name
        if (out / name).exists() and not here.exists():
            problems.append("%s was moved into the output folder from the start folder" % name)
        elif not here.exists():
            problems.append("%s was deleted from the start folder" % name)
        elif here.read_bytes() != data:
            problems.append("%s in the start folder was changed" % name)
    left = sorted(p.name for p in out.glob(SCRATCH_PREFIX + "*"))
    if left:
        problems.append("scratch folder(s) left in the output folder: %s" % ", ".join(left))
    return problems


def _batch_through_window(pairs, settings, window):
    """Run the batch as a user would: the files picked in the real window's file dialog and paired
    there (#145), `settings` set in its widgets, Run pressed from `settings.scratch_dir` (the headless
    run's scratch folder; here, the folder GRACy was started from: the window makes its own scratch
    folder, #144), and Qt's event loop running until the end-of-batch dialog. Fills `window` with
    that dialog (icon name, title, text), the samples the window listed, and how steadily the GUI
    thread ticked."""
    import importlib.util
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("readsFilteringQt", str(WINDOW))
    qt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(qt)
    box = qt.QMessageBox
    app = qt.QtWidgets.QApplication.instance() or qt.QtWidgets.QApplication([])
    icons = {box.Information: "Information", box.Warning: "Warning", box.Critical: "Critical"}
    window["dialog"] = None

    def record(msg):   # the first dialog ends the run, as clicking OK on it would end the user's wait
        window["dialog"] = [icons.get(msg.icon(), str(msg.icon())), msg.windowTitle(), msg.text()]
        app.quit()
        return 0
    box.exec_ = record

    form = qt.QtWidgets.QWidget()
    ui = qt.Ui_Form()
    ui.setupUi(form, settings.installation_directory)
    ui.numThreadsCombo.setCurrentText(str(settings.threads))
    if ui.numThreadsCombo.currentText() != str(settings.threads):
        raise RuntimeError("the window's numThreadsCombo has no %r" % settings.threads)
    for box_, on in ((ui.humanReadsRemovalCheckbox, settings.host_removal),
                     (ui.sampleNameRecodingCheckbox, settings.name_recoding),
                     (ui.adaptersTrimmingCheckbox, settings.trimming),
                     (ui.readsDeduplicationCheckbox, settings.deduplication),
                     (ui.merlinReferenceAlignmentCheckbox, settings.merlin_alignment)):
        box_.setChecked(on)
    for entry, text in ((ui.adapter1Entry, settings.adapter1), (ui.adapter2Entry, settings.adapter2),
                        (ui.bowtieIndexEntry, settings.bowtie_index), (ui.recodingFileEntry, settings.recoding_file),
                        (ui.outputFolderEntry, settings.batch_dir)):
        entry.setText(text)
    # The files are picked in the window's own file dialog, in reverse order, and the window pairs
    # them by name (#145): the batch runs in the window's order (by read-1 path), not `pairs`'.
    picked = [f for pair in pairs for f in pair][::-1]
    qt.QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: (list(picked), ""))
    ui.selectFiles()
    if window["dialog"] is not None or sorted(ui.onlyfiles) != sorted(pairs):
        raise RuntimeError("the window didn't pair the chosen files: %r, dialog %r" % (ui.onlyfiles, window["dialog"]))
    window["samples_shown"] = ui.selectedFilesArea.toPlainText().split("\n")
    form.show()

    ticks = []
    timer = qt.QtCore.QTimer()
    timer.timeout.connect(lambda: ticks.append(time.monotonic()))
    timer.start(TICK_MS)
    qt.QtCore.QTimer.singleShot(0, ui.runButton.click)
    here = os.getcwd()
    os.chdir(settings.scratch_dir)
    try:
        app.exec_()
    finally:
        os.chdir(here)   # the harness's own paths (--golden) are relative to where it was started
    timer.stop()
    window["ticks"] = len(ticks)
    window["max_gap"] = max((b - a for a, b in zip(ticks, ticks[1:])), default=float("inf"))


# --- Fingerprints -------------------------------------------------------------------------------
# Each normalisation below answers a difference observed between two real runs (2026-12-05):
#   _nh_tr_*.fastq: same reads, different order (host removal runs bowtie2 with 4 threads)
#   .eps / .pdf: creation date; .svg: creation date + random element IDs (matplotlib)
DROP = [r"^%%CreationDate:"]
REPLACE = [
    (r"<dc:date>[^<]*</dc:date>", "<dc:date/>"),
    (r"/CreationDate \(D:[^)]*\)", "/CreationDate ()"),
    (r'(id="|#)[mp][0-9a-f]{10}\b', r"\1<ID>"),
]


RUNNER_FILES = ("_logFile.txt", "_tools.log", "batch_summary.txt")   # added by the runner (#46)


def fingerprints(out_dir, skip=()):
    """Output fingerprints. Text-like plots (svg/eps/pdf) are normalised as text; FASTQs compared
    as sorted records; PNGs as bytes (they were byte-identical). Runner files and files of the
    samples in `skip` (the deliberately failing one) are left out."""
    out_dir = Path(out_dir).resolve()
    fp = _module_fingerprints(out_dir)
    return {rel: d for rel, d in fp.items()
            if not rel.endswith(RUNNER_FILES) and not rel.startswith(tuple(s + "_" for s in skip))}


def canonical_summary(text):
    """summaryTable.txt with its sample columns in name order (#145): a column per sample, in the
    order the batch ran them, and through the window that's the window's (merlinVar's sampleB
    first). A table already in name order, as every golden was recorded, comes back unchanged."""
    rows = [line.split("\t") for line in text.split("\n")]
    header = rows[0]
    if len(header) < 3 or header[-1] != "":
        return text
    order = [0] + sorted(range(1, len(header) - 1), key=lambda i: header[i]) + [len(header) - 1]
    return "\n".join("\t".join(row[i] for i in order) if len(row) == len(header) else "\t".join(row)
                     for row in rows)


def _module_fingerprints(out_dir):
    return ms.fingerprint_folder(out_dir, run_dirs=[out_dir.parent], drop=DROP, replace=REPLACE,
                                 binary_suffixes=(".png",),
                                 canonical={".fastq": ms.canonical_fastq, "summaryTable.txt": canonical_summary},
                                 # PDFs hold binary streams: decode losslessly (one char per byte),
                                 # so a changed byte can't vanish into a UTF-8 replacement character
                                 converters={".pdf": lambda path: path.read_bytes().decode("latin-1")})


EXPECTED_OUTPUTS = {"summaryTable.txt"} | {
    "%s%s" % (s, suffix) for _, s in RENAMES for suffix in
    ["_nh_tr_1.fastq", "_nh_tr_2.fastq", "_nh_tr_dd_1.fastq", "_nh_tr_dd_2.fastq"] +
    ["%s_covPlot.%s" % (part, ext) for part in ("", "_nh_tr", "_nh_tr_dd") for ext in ("png", "pdf", "eps", "svg")]}


def main(argv=None):
    import argparse
    import tempfile
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--run-dir", type=Path, default=None, help="default: a fresh folder under tests/_results")
    p.add_argument("--twice", action="store_true", help="run twice (fresh folders) and require identical output")
    p.add_argument("--golden", type=Path, default=None, help="manifest to compare against")
    p.add_argument("--record", type=Path, default=None, help="write the manifest here (after the checks pass)")
    p.add_argument("--outputs", type=Path, nargs="+", default=None,
                   help="check existing output folder(s) from an earlier run instead of running again")
    p.add_argument("--with-failing-sample", action="store_true",
                   help="put a sample the input check rejects first: it must fail alone, the others still match (#46, #86)")
    p.add_argument("--via-window", action="store_true",
                   help="with --with-failing-sample: run the batch through the real reads filtering window, "
                        "offscreen, and check its dialog and that it stayed responsive (#138)")
    args = p.parse_args(argv)
    if args.via_window and not args.with_failing_sample:
        p.error("--via-window checks the --with-failing-sample batch's dialog; give both")
    if args.via_window and args.outputs:
        p.error("--via-window runs the batch; it can't check --outputs from an earlier run")
    failing = args.with_failing_sample
    window = {} if args.via_window else None
    failed = [BROKEN] if failing else []

    if args.outputs:
        outs = [o.resolve() for o in args.outputs]
        print("checking existing outputs: %s" % ", ".join(map(str, outs)))
    else:
        base = (args.run_dir.resolve() if args.run_dir else
                Path(tempfile.mkdtemp(prefix="smoke_readsfiltering_%s_" % time.strftime("%Y%m%d_%H%M%S"),
                                      dir=str(REPO / "tests" / "_results"))))
        base.mkdir(parents=True, exist_ok=True)
        print("run dir   : %s" % base, flush=True)
        outs = [run_once(base / ("run%d" % i), failing, window) for i in range(1, 3 if args.twice else 2)]

    status = 0
    if window is not None:
        problems = check_window(window)
        print("window    : %s" % ("ok (dialog '%s', 2 of 3; GUI timer ticked %d times, longest gap %.2f s)"
                                  % (window["dialog"][1], window["ticks"], window["max_gap"])
                                  if not problems else "FAILED"))
        for line in problems:
            print("  - " + line)
        status |= bool(problems)
    present = {q.name for q in outs[0].iterdir()}
    expected = set(EXPECTED_OUTPUTS) | {"batch_summary.txt"} | {
        s + suffix for s in list(SAMPLE_NAMES) + failed for suffix in ("_logFile.txt", "_tools.log")}
    expected |= {s + "_FAILED" for s in failed}
    problems = check_batch(outs[0], list(SAMPLE_NAMES), failed)
    summary = outs[0] / "batch_summary.txt"
    print("batch     : %s" % (summary.read_text().strip().replace("\n", " | ") if summary.is_file() else "no summary"))
    for line in problems:
        print("  - " + line)
    status |= bool(problems)
    if present != expected:
        print("output files differ from the expected set: %s" % sorted(present ^ expected))
        status = 1
    else:
        problems = check_summary(outs[0] / "summaryTable.txt", SAMPLE_NAMES)
        for s, t in sorted(read_summary(outs[0] / "summaryTable.txt").items()):
            counts = [int(t[r]) for r in COUNT_ROWS]
            print("%-9s: reads %s; %.1f%% removed as host; %.1f%% of Merlin covered" % (
                s, " -> ".join(map(str, counts)), 100.0 * (1 - counts[1] / counts[0]),
                100.0 * t["Number of bases covered by original reads"] / MERLIN_LENGTH))
        print("sanity    : %s" % ("plausible" if not problems else "IMPLAUSIBLE"))
        for line in problems:
            print("  - " + line)
        status |= bool(problems)
    fp = fingerprints(outs[0], failed)
    if len(outs) > 1:
        diffs = ms.compare(fp, fingerprints(outs[1], failed))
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
    return status


if __name__ == "__main__":
    sys.exit(main())
