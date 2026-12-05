"""smoke_readsfiltering.py — end-to-end smoke test of the reads-filtering module (#69), before #46.

Drives the real readsFilteringQt.py headless (shared driver: module_smoke.py) with ALL FIVE steps
on, on a two-sample batch (testDataset/reads/merlin_* and merlinVar_*):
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
STEPS = ("humanReadsRemovalCheckbox", "sampleNameRecodingCheckbox", "adaptersTrimmingCheckbox",
         "readsDeduplicationCheckbox", "merlinReferenceAlignmentCheckbox")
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
def run_once(run_dir, failing=False):
    run_dir = Path(run_dir).resolve()
    index, table = prepare_inputs(run_dir / "inputs", failing)
    work, out = run_dir / "work", run_dir / "output"
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    mod = ms.load_module("readsFiltering/readsFilteringQt.py")
    app, ui, shown = ms.make_widget(mod)
    ui.onlyfiles = [(str(READS / (s + "_1.fastq")), str(READS / (s + "_2.fastq"))) for s, _ in RENAMES]
    names = [s for s, _ in RENAMES]
    if failing:   # first, so the run also shows a failed sample doesn't leak into the next one
        ui.onlyfiles.insert(0, tuple(str(p) for p in write_broken_sample(run_dir / "inputs")))
        names.insert(0, BROKEN)
    ui.selectedFilesArea.setPlainText("\n".join(names))
    ui.outputFolderEntry.setText(str(out))
    ui.bowtieIndexEntry.setText(str(index))
    ui.recodingFileEntry.setText(str(table))
    for step in STEPS:
        getattr(ui, step).setChecked(True)
    ui.numThreadsCombo.setCurrentText(THREADS)
    assert ui.numThreadsCombo.currentText() == THREADS
    started = time.time()
    with ms.chdir(work):
        ui.runTool(mod.installationDirectory)
    app.processEvents()
    print("reads filtering ran in %.0f s" % (time.time() - started), flush=True)
    for text in shown:
        print("module dialog: %s" % text)
    return out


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


def _module_fingerprints(out_dir):
    return ms.fingerprint_folder(out_dir, run_dirs=[out_dir.parent], drop=DROP, replace=REPLACE,
                                 binary_suffixes=(".png",), canonical={".fastq": ms.canonical_fastq},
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
    args = p.parse_args(argv)
    failing = args.with_failing_sample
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
        outs = [run_once(base / ("run%d" % i), failing) for i in range(1, 3 if args.twice else 2)]

    status = 0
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
