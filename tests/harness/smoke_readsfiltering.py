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
Merlin with >= 90% mapping.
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
        # The module's "Percentage of bases covered" row is really a fraction (e.g. 0.95), unlike the
        # other Percentage rows, so breadth is computed from the base count and Merlin's length.
        covered = t.get("Number of bases covered by original reads")
        breadth = 100.0 * covered / MERLIN_LENGTH if isinstance(covered, float) else None
        if breadth is None or breadth < MIN_BREADTH_PCT:
            problems.append("%s: original reads covered %s of Merlin's %d bases (%s; expected >= %.0f%%)"
                            % (s, covered, MERLIN_LENGTH, "%.1f%%" % breadth if breadth is not None else "?", MIN_BREADTH_PCT))
        mapping = t.get("Percentage Original reads mapping to Merlin")
        if not isinstance(mapping, float) or mapping < MIN_MAPPING_PCT:
            problems.append("%s: %s%% of original reads mapping to Merlin (expected >= %.0f%%)" % (s, mapping, MIN_MAPPING_PCT))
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


def write_recoding_table(folder):
    path = Path(folder) / "recoding.tsv"
    path.write_text("".join("%s_1.fastq\t%s_1.fastq\n" % pair for pair in RENAMES))
    return path


def prepare_inputs(folder):
    """Host bowtie2 index + recoding table in `folder`; returns (index .rev.1.bt2 path, table)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    host = write_host_fasta(folder)
    subprocess.run([str(REPO / "src" / "conda" / "bin" / "python"), str(REPO / "src" / "conda" / "bin" / "bowtie2-build"),
                    "-q", str(host), str(folder / "host")], check=True)
    return folder / "host.rev.1.bt2", write_recoding_table(folder)


# --- The run ------------------------------------------------------------------------------------
def run_once(run_dir):
    run_dir = Path(run_dir).resolve()
    index, table = prepare_inputs(run_dir / "inputs")
    work, out = run_dir / "work", run_dir / "output"
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    mod = ms.load_module("readsFiltering/readsFilteringQt.py")
    app, ui, shown = ms.make_widget(mod)
    ui.onlyfiles = [(str(READS / (s + "_1.fastq")), str(READS / (s + "_2.fastq"))) for s, _ in RENAMES]
    ui.selectedFilesArea.setPlainText("\n".join(s for s, _ in RENAMES))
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


def fingerprints(out_dir):
    """Output fingerprints. Text-like plots (svg/eps/pdf) are normalised as text; FASTQs compared
    as sorted records; PNGs as bytes (they were byte-identical)."""
    out_dir = Path(out_dir).resolve()
    return ms.fingerprint_folder(out_dir, run_dirs=[out_dir.parent], drop=DROP, replace=REPLACE,
                                 binary_suffixes=(".png",), canonical={".fastq": ms.canonical_fastq},
                                 # PDFs hold binary streams: decode losslessly (one char per byte),
                                 # so a changed byte can't vanish into a UTF-8 replacement character
                                 converters={".pdf": lambda path: path.read_bytes().decode("latin-1")})


EXPECTED_OUTPUTS = {"summaryTable.txt"} | {
    "%s%s" % (s, suffix) for _, s in RENAMES for suffix in
    ["_nh_tr_1.fastq", "_nh_tr_2.fastq", "_nh_tr_dd_1.fastq", "_nh_tr_dd_2.fastq"] +
    ["%s_covPlot.%s" % (part, ext) for part in ("", "_nh_tr_dd") for ext in ("png", "pdf", "eps", "svg")]}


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
    args = p.parse_args(argv)

    if args.outputs:
        outs = [o.resolve() for o in args.outputs]
        print("checking existing outputs: %s" % ", ".join(map(str, outs)))
    else:
        base = (args.run_dir.resolve() if args.run_dir else
                Path(tempfile.mkdtemp(prefix="smoke_readsfiltering_%s_" % time.strftime("%Y%m%d_%H%M%S"),
                                      dir=str(REPO / "tests" / "_results"))))
        base.mkdir(parents=True, exist_ok=True)
        print("run dir   : %s" % base, flush=True)
        outs = [run_once(base / ("run%d" % i)) for i in range(1, 3 if args.twice else 2)]

    status = 0
    present = {q.name for q in outs[0].iterdir()}
    if present != EXPECTED_OUTPUTS:
        print("output files differ from the expected set: %s" % sorted(present ^ EXPECTED_OUTPUTS))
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
    fp = fingerprints(outs[0])
    if len(outs) > 1:
        diffs = ms.compare(fp, fingerprints(outs[1]))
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
