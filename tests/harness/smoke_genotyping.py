"""smoke_genotyping.py — end-to-end smoke test of the genotyping module (#66), before #47 migrates it.

Calls the headless pipeline, genotypingpipeline.genotype_batch (#134, ADR-0007), with no window and no Qt
(before #134 it drove genotypingQt.py offscreen), on a two-sample batch:
  merlin    testDataset/reads/merlin_{1,2}.fastq    - reads from the Merlin reference itself
  merlinVar testDataset/reads/merlinVar_{1,2}.fastq - Merlin + ~3,900 SNPs
with the module's defaults (k-mer DB mainDB_seqs_filtered.txt, minimum genotype share 0.01,
minimum reads 10, threads 8), then genotypeplot.plot_genotypes, the window's Plot drawing, on the two IDCards.

Outputs: <sample>_1_IDCard.txt (genotype calls for 13 hypervariable genes), <sample>_1_logFile.txt
(run times "at HH:MM" normalised away) and genotypes.png. Since the command-runner migration (#47)
also <sample>_1_tools.log and batch_summary.txt, and the runner's "HH:MM:SS OK tool" log lines: none
of these are fingerprinted (the golden predates them); the batch summary is checked instead.

--with-failing-sample (#47) adds a third sample, `broken` (1,000 merlin pairs with one quality line
cut short), which the input check rejects (#86; before, bowtie2 did): it must fail alone in stage
"input check" (broken_1_FAILED, no IDCard), the summary must say 2 of 3, and merlin + merlinVar must still match the golden.

--via-window (with --with-failing-sample) runs that batch through the real genotyping window instead,
offscreen, on its worker thread (#139): the same settings typed into its fields, Genotype! pressed, and
Qt's event loop run until the end-of-batch dialog, which must say 2 of 3 as a warning, while a timer on
the GUI thread kept ticking. The harness then plots, as without the window.

--mixed-sample (#237) genotypes one sample instead, `mixed`: merlin's first 70,000 read pairs and 30,000
pairs simulated by wgsim (seed 237, 150 bp, 0.1% errors, no indels) from PAV11 (KJ361965.1 in
data/merlinReference/hcmv_genomes.fasta), a clinical strain whose genotypes differ from Merlin's in 10 of
13 genes. The reads are made at run time, not committed. Where the strains differ the gene must have
both genotypes, Merlin's on top and PAV11's second at 0.10-0.45; where they agree, one; and the sample
must complete with the "likely mixed infection" warning. No golden: the checks are the rule.

Sanity (thresholds fixed before the first real run was examined), against Merlin's genotypes in
src/scripts/genotyping/fastaFiles/geneClassification.fasta: merlin must have Merlin's genotype as
the top call in all 13 genes; merlinVar in at least 11 of 13 (its SNPs can break some 17-mers).

Memory: each `jellyfish count -m 17 -s 100M` peaks at ~367 MB resident (measured 2026-12-07, #149;
with the old `-s 6G` it was ~9.3 GB, and the dev box's 9.7 GB killed it). `-s` is only jellyfish's
initial hash size: it doubles as needed, so the counts don't depend on it (#149: forced to double with
`-s 100k`, the golden still matched). ~1 min 15 s per run.

Usage (bundled interpreter):
  bash tests/harness/smoke_genotyping.sh                       # run, check plausibility, print manifest
  bash tests/harness/smoke_genotyping.sh --twice               # determinism: two runs must match
  bash tests/harness/smoke_genotyping.sh --golden tests/expected/smoke_genotyping.manifest
  bash tests/harness/smoke_genotyping.sh --record tests/expected/smoke_genotyping.manifest
  bash tests/harness/smoke_genotyping.sh --with-failing-sample --golden tests/expected/smoke_genotyping.manifest
  bash tests/harness/smoke_genotyping.sh --with-failing-sample --via-window --golden tests/expected/smoke_genotyping.manifest
  bash tests/harness/smoke_genotyping.sh --mixed-sample
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import module_smoke as ms  # noqa: E402

REPO = ms.REPO

# Merlin's genotype per gene, from fastaFiles/geneClassification.fasta (">gene_Merlin_genotype").
MERLIN_GENOTYPES = {
    "rl5a": "G1", "rl6": "G1", "rl12": "G8", "rl13": "G8", "ul1": "G8", "ul9": "G2", "ul11": "G1",
    "ul20": "G6", "ul73": "G4D", "ul74": "G5", "ul120": "G4B", "ul139": "G1A", "ul146": "G2",
}
MIN_VARIANT_AGREEMENT = 11

# PAV11's genotype per gene (#237), as genotyping calls it on 30,000 wgsim pairs of KJ361965.1 alone.
PAV11 = "KJ361965.1"
PAV11_GENOTYPES = {
    "rl5a": "G1", "rl6": "G1", "rl12": "G1A", "rl13": "G1", "ul1": "G1", "ul9": "G4", "ul11": "G1",
    "ul20": "G2", "ul73": "G2", "ul74": "G2B", "ul120": "G2B", "ul139": "G6", "ul146": "G11",
}
MIXED = "mixed"
MIXED_MERLIN_PAIRS, MIXED_PAV11_PAIRS = 70000, 30000
MINOR_SHARE = (0.10, 0.45)   # PAV11's share where it differs: 0.3 by reads, k-mer counts vary


# --- Pure parts ---------------------------------------------------------------------------------
def read_idcard(path):
    """{gene: [(genotype, fraction, total reads, matched k-mers), ...]}; [] for a gene with no call."""
    calls = {}
    for line in Path(path).read_text().splitlines():
        if not line.strip():
            continue
        fields = line.split("\t")
        calls[fields[0]] = [(fields[i], float(fields[i + 1]), int(fields[i + 2]), int(fields[i + 3]))
                            for i in range(1, len(fields) - 3, 4)]
    return calls


def top_call(calls):
    return max(calls, key=lambda c: c[1])[0] if calls else None


def _disagreements(calls):
    return ["%s: top call %s, Merlin is %s" % (gene, top_call(calls.get(gene, [])) or "none", want)
            for gene, want in sorted(MERLIN_GENOTYPES.items()) if top_call(calls.get(gene, [])) != want]


def check_mixed_sample(calls, warnings):
    """Problems with the mixed sample's ID card (`calls`, as read_idcard gives) and its warnings."""
    problems = []
    # That one only: at about 125-fold, with every gene called, nothing says the sample is thin (#293).
    if len(warnings) != 1 or not warnings[0].startswith("likely mixed infection: "):
        problems.append("mixed: expected the likely-mixed-infection warning alone (warnings: %s)" % (warnings or "none"))
    for gene, merlin in MERLIN_GENOTYPES.items():
        got = sorted(calls.get(gene, []), key=lambda c: -c[1])
        other = PAV11_GENOTYPES[gene]
        if other == merlin:
            if [c[0] for c in got] != [merlin]:
                problems.append("mixed: %s: both strains are %s, got %s" % (gene, merlin, [c[:2] for c in got]))
        elif [c[0] for c in got] != [merlin, other]:
            problems.append("mixed: %s: expected %s then %s, got %s" % (gene, merlin, other, [c[:2] for c in got]))
        elif not MINOR_SHARE[0] <= got[1][1] <= MINOR_SHARE[1]:
            problems.append("mixed: %s: %s's share %.2f outside %.2f-%.2f" % ((gene, other, got[1][1]) + MINOR_SHARE))
    return problems


def write_mixed_sample(folder):
    """mixed_{1,2}.fastq: merlin's first pairs and wgsim pairs from PAV11 (seed 237). Returns the pair."""
    import subprocess
    sys.path.insert(0, str(REPO / "src" / "scripts" / "utils"))
    import toolrunner
    from Bio import SeqIO
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    genome = folder / "pav11.fasta"
    SeqIO.write([r for r in SeqIO.parse(str(REPO / "data" / "merlinReference" / "hcmv_genomes.fasta"), "fasta")
                 if r.id == PAV11], str(genome), "fasta")
    wgsim = REPO / "src" / toolrunner.TOOLS["samtools"][0] / "bin" / "wgsim"   # ships with samtools
    sim = [folder / "pav11_1.fastq", folder / "pav11_2.fastq"]
    subprocess.run([str(wgsim), "-S", "237", "-N", str(MIXED_PAV11_PAIRS), "-1", "150", "-2", "150",
                    "-e", "0.001", "-r", "0", "-R", "0", str(genome), str(sim[0]), str(sim[1])],
                   check=True, stdout=subprocess.DEVNULL)
    pair = []
    for mate in (1, 2):
        path = folder / ("%s_%d.fastq" % (MIXED, mate))
        with open(str(path), "w") as out, open(str(READS / ("merlin_%d.fastq" % mate))) as merlin:
            for i, line in enumerate(merlin):
                if i >= 4 * MIXED_MERLIN_PAIRS:
                    break
                out.write(line)
            out.write(sim[mate - 1].read_text())
        pair.append(str(path))
    return tuple(pair)


def run_mixed(run_dir):
    """Genotype the mixed sample alone; returns its problems."""
    sys.path.insert(0, str(REPO / "src" / "scripts" / "utils"))
    import genotypingpipeline
    run_dir = Path(run_dir).resolve()
    work, out = run_dir / "work", run_dir / "output"
    work.mkdir(parents=True, exist_ok=True)
    pair = write_mixed_sample(run_dir / "inputs")
    settings = genotypingpipeline.RunSettings(
        batch_dir=str(out), db_file=str(REPO) + "/src/scripts/genotyping/kmerDB/mainDB_seqs_filtered.txt",
        min_reads=10, min_share=0.01, threads=8, installation_directory=str(REPO) + "/",
        scratch_dir=str(work))
    [result] = genotypingpipeline.genotype_batch([pair], settings)
    if not result.ok:
        return ["mixed: FAILED in stage %s: %s" % (result.stage, result.reason)]
    print("warnings  : %s" % ("; ".join(result.warnings) or "none"))
    calls = read_idcard(out / (MIXED + "_1_IDCard.txt"))
    print("mixed     : %s" % ", ".join("%s=%s" % (g, "/".join("%s %.2f" % c[:2] for c in sorted(calls.get(g, []), key=lambda c: -c[1])) or "-")
                                       for g in MERLIN_GENOTYPES))
    return check_mixed_sample(calls, result.warnings)


def check_merlin_sample(calls):
    return ["merlin: " + d for d in _disagreements(calls)]


def check_variant_sample(calls):
    off = _disagreements(calls)
    agree = len(MERLIN_GENOTYPES) - len(off)
    if agree < MIN_VARIANT_AGREEMENT:
        return ["merlinVar: Merlin's genotype is the top call in %d of %d genes (expected >= %d)"
                % (agree, len(MERLIN_GENOTYPES), MIN_VARIANT_AGREEMENT)] + ["merlinVar: " + d for d in off]
    return []


REPLACE = [
    (r"(?m) at \d\d:\d\d$", " at <TIME>"),                    # the log's "started/ended at HH:MM"
    # #47: the command runner's one line per tool run ("\nHH:MM:SS OK tool (s)\n", ADR-0004 dec. 8),
    # added to the log by the migration; the golden pins the module's own lines, recorded before it.
    (r"\n\d\d:\d\d:\d\d OK [^\n]*\n", ""),
]
# Files the command runner adds (#47): full tool output with timings, and the batch summary
# (checked by main() instead). Not part of the golden, which predates them.
RUNNER_FILES = ("_tools.log", "batch_summary.txt")


def fingerprints(out_dir, skip_samples=()):
    """Fingerprints of the module's outputs; runner files and `skip_samples` (e.g. the deliberately
    failing sample) are left out."""
    out_dir = Path(out_dir).resolve()
    fp = ms.fingerprint_folder(out_dir, run_dirs=[out_dir.parent], replace=REPLACE)
    return {rel: digest for rel, digest in fp.items()
            if not rel.endswith(RUNNER_FILES) and not rel.startswith(tuple(s + "_1_" for s in skip_samples))}


# --- Per-sample failover (#47) -----------------------------------------------------------------
BROKEN = "broken"
BROKEN_READS = 1000          # read pairs taken from merlin
BROKEN_RECORD = 500          # 0-based record whose quality line loses its last 10 characters
FAILED_STAGE = "input check"   # #86: caught before any tool reads the reads
FAILED_ERROR = ("error: FastqError: broken_1.fastq: record 501 has a quality line of length 140 "
                "but a sequence of length 150")


def write_broken_sample(folder):
    """broken_{1,2}.fastq: the first 1,000 merlin pairs, with one record's quality line shorter than
    its read. The input check rejects it before any tool reads it, so the sample fails in stage
    "input check" (#86; before, bowtie2 aborted on it in stage "reference coverage")."""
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
    """Problems with the batch outcome: the summary's count, a FAILED marker (stage, the input check's message) and no
    IDCard for each failed sample, no marker for the others. [] if as expected."""
    out_dir = Path(out_dir)
    problems = []
    summary = out_dir / "batch_summary.txt"
    want = "%d of %d samples completed." % (len(ok), len(ok) + len(failed))
    first = summary.read_text().splitlines()[0] if summary.is_file() else "(no batch_summary.txt)"
    if first != want:
        problems.append("batch summary says %r, expected %r" % (first, want))
    for s in failed:
        marker = out_dir / (s + "_1_FAILED")
        text = marker.read_text() if marker.is_file() else ""
        if not text:
            problems.append("%s: no FAILED marker" % s)
        elif "stage: %s\n" % FAILED_STAGE not in text or FAILED_ERROR not in text:
            problems.append("%s: marker doesn't name stage %r and the input check's message (#86)" % (s, FAILED_STAGE))
        if (out_dir / (s + "_1_IDCard.txt")).exists():
            problems.append("%s: failed but has an IDCard in the output folder" % s)
    for s in ok:
        if (out_dir / (s + "_1_FAILED")).exists():
            problems.append("%s: has a FAILED marker" % s)
        if not (out_dir / (s + "_1_IDCard.txt")).is_file():
            problems.append("%s: no IDCard" % s)
    return problems


# --- The run ------------------------------------------------------------------------------------
import shutil  # noqa: E402
import time  # noqa: E402

READS = REPO / "testDataset" / "reads"
SAMPLES = ("merlin", "merlinVar")
PLOT_NAME = "genotypes"


def expected_outputs(failing=False):
    """Module outputs, plus what the command runner adds (#47): a tools.log per sample and the batch
    summary; a failing sample has a log, a tools.log and a FAILED marker, but no IDCard."""
    names = {s + "_1" + suffix for s in SAMPLES for suffix in ("_IDCard.txt", "_logFile.txt", "_tools.log")}
    names |= {PLOT_NAME + ".png", "batch_summary.txt"}
    if failing:
        names |= {BROKEN + "_1" + suffix for suffix in ("_logFile.txt", "_tools.log", "_FAILED")}
    return names


def run_once(run_dir, failing=False, window=None):
    """Run the batch and the plot; return the output folder. With `window`, a dict, the batch runs
    through the real window instead (#139), which fills it in (see _batch_through_window)."""
    run_dir = Path(run_dir).resolve()
    work, out = run_dir / "work", run_dir / "output"
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(REPO / "src" / "scripts" / "utils"))
    import genotypingpipeline
    import genotypeplot
    pairs = [(str(READS / (s + "_1.fastq")), str(READS / (s + "_2.fastq"))) for s in SAMPLES]
    if failing:
        # The pipeline sorts samples by full path: with all three in one folder, broken sorts first,
        # so the run also shows that a failed sample doesn't leak into the next one.
        inputs = run_dir / "inputs"
        broken = write_broken_sample(inputs)
        for s in SAMPLES:
            for mate in (1, 2):
                shutil.copyfile(str(READS / ("%s_%d.fastq" % (s, mate))), str(inputs / ("%s_%d.fastq" % (s, mate))))
        pairs = [tuple(str(p) for p in broken)] + [
            (str(inputs / (s + "_1.fastq")), str(inputs / (s + "_2.fastq"))) for s in SAMPLES]
        assert sorted(pairs)[0][0] == str(broken[0])
    # The window's defaults: k-mer DB mainDB_seqs_filtered.txt, minimum reads 10, minimum genotype share 0.01, 8 threads.
    settings = genotypingpipeline.RunSettings(
        batch_dir=str(out), db_file=str(REPO) + "/src/scripts/genotyping/kmerDB/mainDB_seqs_filtered.txt",
        min_reads=10, min_share=0.01, threads=8, installation_directory=str(REPO) + "/",
        scratch_dir=str(work))
    started = time.time()
    if window is not None:
        write_decoys(work)   # Genotype! is pressed from here: the folder GRACy was started from (#152)
        _batch_through_window(pairs, settings, window)
        print("genotyping ran in %.0f s (through the window)" % (time.time() - started), flush=True)
        window["start_folder"] = check_start_folder(work, out)
    else:
        results = genotypingpipeline.genotype_batch(pairs, settings)
        print("genotyping ran in %.0f s" % (time.time() - started), flush=True)
        for r in results:
            print("sample %s: %s" % (r.name, "ok" if r.ok else "FAILED in stage %s" % r.stage))
    # Plot, as the window's Plot action does with the IDCards chosen and the name entered.
    cards = sorted(str(p) for p in out.glob("*_IDCard.txt"))
    genotypeplot.plot_genotypes(cards, str(out) + "/" + PLOT_NAME + ".png")
    left = sorted(p.name for p in work.iterdir())
    if left:
        print("left in the working folder: %s" % ", ".join(left))
    return out


# --- Through the window (#139): the batch on the window's worker thread --------------------------
WINDOW = REPO / "src" / "scripts" / "genotyping" / "genotypingQt.py"
TICK_MS = 50          # a timer on the window's (GUI) thread ticks this often while the batch runs
MAX_FROZEN_S = 2.0    # the longest the window may go without a tick: it repaints and answers


# #152: what a user might keep in the folder GRACy is started from, of the kinds genotyping used to
# delete when it worked there (every *.jf, counts.txt, null, alignmenthsbfy43223.*), and a file named
# after a sample. The failed sample's partial ID card must not be left there either.
DECOYS = {
    "mine.jf": b"the user's own jellyfish database\n",
    "counts.txt": b"the user's counts\n",
    "null": b"a file the user happened to call null\n",
    "alignmenthsbfy43223.bam": b"not really a BAM\n",
    "merlin_notes.txt": b"the user's notes on merlin\n",
}


def write_decoys(folder):
    ms.write_decoys(folder, DECOYS)


def check_start_folder(start, out):
    """Problems if a decoy in `start` was deleted, moved into `out` or changed, if the failed sample's
    ID card was left in `start`, or if a scratch folder was left in `out` (#152)."""
    return ms.check_start_folder(start, out, DECOYS, "genotyping", absent=["broken_1_IDCard.txt"])


def check_window(window):
    """What the window reported for a --with-failing-sample --via-window run: its end-of-batch dialog
    says 2 of 3 completed, as a warning, and its timer kept ticking (#139). Returns problems."""
    problems = []
    dialog = window.get("dialog")
    if dialog is None:
        problems.append("the window showed no end-of-batch dialog")
    elif dialog[:2] != ["Warning", "Genotyping finished"] or "2 of 3 samples completed" not in dialog[2]:
        problems.append("the window's dialog is %r, expected a Warning 'Genotyping finished' saying "
                        "'2 of 3 samples completed'" % (dialog,))
    if window.get("max_gap", float("inf")) > MAX_FROZEN_S:
        problems.append("the window froze: its timer went %.1f s without a tick (at most %.1f s allowed; "
                        "%d ticks in all)" % (window.get("max_gap", float("inf")), MAX_FROZEN_S,
                                              window.get("ticks", 0)))
    return problems


def _batch_through_window(pairs, settings, window):
    """Run the batch as a user would: the pairs picked in the real window, `settings` typed into its
    fields, Genotype! pressed from `settings.scratch_dir` (the headless run's scratch folder; here, the
    folder GRACy was started from: the window makes its own scratch folder, #152), and Qt's event loop running until the end-of-batch dialog. Fills `window` with that
    dialog (icon name, title, text) and how steadily the GUI thread ticked."""
    import importlib.util
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("genotypingQt", str(WINDOW))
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
    db_dir = settings.installation_directory + "src/scripts/genotyping/kmerDB/"
    # As "Change DB" fills it (#151): a database in kmerDB/ by its bare name, any other by its full path.
    db_entry = settings.db_file[len(db_dir):] if settings.db_file.startswith(db_dir) else settings.db_file
    for entry, text in ((ui.outputFolderEntry, settings.batch_dir), (ui.dbEntry, db_entry),
                        (ui.minimumReadsEntry, str(settings.min_reads)),
                        (ui.minShareEntry, str(settings.min_share)),
                        (ui.numThreadsEntry, str(settings.threads))):
        entry.setText(text)
    ui.onlyfiles = list(pairs)          # what its file dialog does when the pairs are picked
    for a, _ in pairs:
        ui.selectedFilesArea.append(qt.get_prefix(os.path.basename(a)))
    form.show()

    ticks = []
    timer = qt.QtCore.QTimer()
    timer.timeout.connect(lambda: ticks.append(time.monotonic()))
    timer.start(TICK_MS)
    qt.QtCore.QTimer.singleShot(0, ui.genotypeButton.click)
    here = os.getcwd()
    os.chdir(settings.scratch_dir)
    try:
        app.exec_()
    finally:
        os.chdir(here)   # the harness's own paths (--golden) are relative to where it was started
    timer.stop()
    window["ticks"] = len(ticks)
    window["max_gap"] = max((b - a for a, b in zip(ticks, ticks[1:])), default=float("inf"))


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
                   help="add a sample the input check rejects: it must fail alone, and the others still match (#47, #86)")
    p.add_argument("--via-window", action="store_true",
                   help="with --with-failing-sample: run the batch through the real genotyping window, "
                        "offscreen, and check its dialog and that it stayed responsive (#139)")
    p.add_argument("--mixed-sample", action="store_true",
                   help="genotype merlin mixed 70:30 with simulated PAV11 reads instead: it must be flagged (#237)")
    args = p.parse_args(argv)
    if args.mixed_sample:
        if args.twice or args.golden or args.record or args.outputs or args.with_failing_sample or args.via_window:
            p.error("--mixed-sample runs alone: it has no golden")
        (REPO / "tests" / "_results").mkdir(parents=True, exist_ok=True)
        base = (args.run_dir.resolve() if args.run_dir else
                Path(tempfile.mkdtemp(prefix="smoke_genotyping_mixed_%s_" % time.strftime("%Y%m%d_%H%M%S"),
                                      dir=str(REPO / "tests" / "_results"))))
        print("run dir   : %s" % base, flush=True)
        problems = run_mixed(base)
        print("mixed     : %s" % ("flagged as expected" if not problems else "FAILED"))
        for line in problems:
            print("  - " + line)
        return int(bool(problems))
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
        (REPO / "tests" / "_results").mkdir(parents=True, exist_ok=True)  # absent in a fresh clone (gitignored)
        base = (args.run_dir.resolve() if args.run_dir else
                Path(tempfile.mkdtemp(prefix="smoke_genotyping_%s_" % time.strftime("%Y%m%d_%H%M%S"),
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
        # Reported on its own line: the tick limit above fails until #175 (#152).
        problems = window.get("start_folder", [])
        print("start     : %s" % ("ok (decoys untouched, no ID card left, no scratch folder left)"
                                  if not problems else "FAILED"))
        for line in problems:
            print("  - " + line)
        status |= bool(problems)
    present = {q.name for q in outs[0].iterdir()}
    expected = expected_outputs(failing)
    if present != expected:
        print("unexpected output files: %s" % sorted(present ^ expected))
        status = 1
    else:
        problems = check_batch(outs[0], list(SAMPLES), failed)
        print("batch     : %s" % ((outs[0] / "batch_summary.txt").read_text().strip().replace("\n", " | ")))
        for line in problems:
            print("  - " + line)
        status |= bool(problems)
        for sample, check in (("merlin", check_merlin_sample), ("merlinVar", check_variant_sample)):
            calls = read_idcard(outs[0] / (sample + "_1_IDCard.txt"))
            print("%-9s : %s" % (sample, ", ".join("%s=%s" % (g, top_call(calls.get(g, [])) or "-")
                                                  for g in MERLIN_GENOTYPES)))
            problems = check(calls)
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
    print("\nmanifest:")
    for rel in sorted(fp):
        print("  %s  %s" % (fp[rel], rel))
    return status


if __name__ == "__main__":
    sys.exit(main())
