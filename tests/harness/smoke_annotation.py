"""smoke_annotation.py — end-to-end smoke test of the annotation module (#67), before #49 migrates it.

Calls the real pipeline, annotationpipeline.annotate_batch (#136; before, it drove annotationQt.py
through module_smoke.py), with no window, on a two-genome batch:
  merlin_reference.fasta  - data/merlinReference/hcmv_genome.fasta (the Merlin reference)
  merlinVar_genome.fasta  - the merlinVar golden genome (Merlin + ~3,900 SNPs), from
                            tests/fixtures/annotation/merlinVar_genome.fasta.gz
and checks its outputs (per genome: _annotation.gff, _cds.fasta, _proteins.fasta,
_annotationWarnings.txt) for plausibility and against a golden manifest.

Outputs are compared byte for byte (#246). The module ran its loci in os.listdir() order, which
depends on the filesystem, so they were compared in sorted form (GFF lines, FASTA records, and warning
lines since #238), which hid the difference users saw. The loci now run in sorted order and each
locus's warnings are one paragraph, so the same genome gives the same files on every machine, and the
golden pins their order.

Usage (bundled interpreter; ~11 minutes per genome, so ~22 per run):
  bash tests/harness/smoke_annotation.sh                       # run, check plausibility, print manifest
  bash tests/harness/smoke_annotation.sh --twice               # determinism: two runs must match
  bash tests/harness/smoke_annotation.sh --golden tests/expected/smoke_annotation.manifest
  bash tests/harness/smoke_annotation.sh --record tests/expected/smoke_annotation.manifest
  ... --export-snp-fixture tests/fixtures/snpcalling   # Merlin GFF + CDS for #68 (gzipped)
  bash tests/harness/smoke_annotation.sh --with-failing-sample --golden tests/expected/smoke_annotation.manifest
  bash tests/harness/smoke_annotation.sh --with-failing-sample --via-window --golden tests/expected/smoke_annotation.manifest

Since the command-runner migration (#49) the module also writes <genome>_logFile.txt,
<genome>_tools.log and batch_summary.txt: none is fingerprinted (the golden predates them); the
batch summary is checked instead. --with-failing-sample puts a genome that isn't FASTA
(broken.fasta) first in the batch: it must fail alone in stage "gene models", refused by GRACy's input
check (#225: broken.fasta_FAILED says "error: GenomeFileError: ..."; before, makeblastdb refused it),
with no annotation files, the summary must say 2 of 3, and the two real genomes must still match the
golden.

--via-window (with --with-failing-sample) runs that batch through the real annotation window instead,
offscreen, on its worker thread (#141): the genomes picked, the output folder entered, Run pressed, and
Qt's event loop run until the end-of-batch dialog, which must say 2 of 3 as a warning, while a timer on
the GUI thread never went more than 2 s without a tick. It reports the longest gap, the evidence that
annotation's in-process work (pairwise2, GFF refinement) doesn't starve the GUI thread of the GIL.

In every mode the genomes' folder (inputs/) also holds two decoys named after a genome, and is
read-only while the batch runs; nothing in it may appear, disappear or change, and no scratch folder
may be left in the output folder (#160: makeblastdb wrote BLAST databases beside the user's genome,
and a run started from the genomes' folder moved the genome and the decoys into the output folder).
--via-window starts the window from that folder, as a user who opened GRACy there would.
"""

import argparse
import gzip
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import module_smoke as ms  # noqa: E402

REPO = ms.REPO
GENOMES = ("merlin_reference.fasta", "merlinVar_genome.fasta")
REFERENCE = REPO / "data" / "merlinReference" / "hcmv_genome.fasta"
VAR_FIXTURE = REPO / "tests" / "fixtures" / "annotation" / "merlinVar_genome.fasta.gz"
OUTPUT_SUFFIXES = ("_annotation.gff", "_cds.fasta", "_proteins.fasta", "_annotationWarnings.txt")
DEFAULT_RESULTS = REPO / "tests" / "_results"

# Sanity: well-known HCMV genes that must be annotated in any complete genome, and a plausible
# gene count (the Merlin reference gives 174 gene features).
CANONICAL_GENES = ("UL54", "UL55", "UL75", "UL83", "UL97", "UL123", "US28")
MIN_GENES, MAX_GENES = 150, 200
PSEUDOGENE_LINE = "Gene %s is a pseudogene!\n"          # a pseudogene's outcome (#302), then why
STOP_EXPLAINED = "interrupted by an early stop codon"
# Genomes whose internal-stop genes are known exactly. Maintainer, 2026-12-05: a stop in UL128 is
# expected for the Merlin reference genome. Other genomes (merlinVar) only need every stop explained
# in the warnings file, since their SNPs could legitimately create others.
EXPECTED_INTERNAL_STOPS = {"merlin_reference.fasta": {"UL128"}}
# What the batch summary says about a genome whose annotation is known exactly (#302).
EXPECTED_WARNINGS = {"merlin_reference.fasta": "1 pseudogene: UL128"}


# --- Pure parts ---------------------------------------------------------------------------------
def prepare_inputs(folder):
    """Copy the two genomes into `folder` (outside the module's working folder) and return paths."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    ref = folder / GENOMES[0]
    shutil.copyfile(str(REFERENCE), str(ref))
    var = folder / GENOMES[1]
    var.write_bytes(gzip.decompress(VAR_FIXTURE.read_bytes()))
    return [ref, var]


def _fasta(path):
    records, name = {}, None
    for line in Path(path).read_text().splitlines():
        if line.startswith(">"):
            name = line[1:].split()[0]
            records[name] = ""
        elif name is not None:
            records[name] += line.strip()
    return records


def _genes(out_dir, genome):
    """({gene: coding sequence}, the pseudogenes) from the CDS file, without its non-coding RNAs. The
    proteins file leaves pseudogenes out (#302), so internal stops are looked for here."""
    out_dir = Path(out_dir)
    gff = out_dir / (genome + "_annotation.gff")
    rnas = {line.split("\tID=")[1].split("_mRNA;")[0] for line in (gff.read_text().splitlines() if gff.is_file() else ())
            if "\tlncRNA\t" in line}
    cds = out_dir / (genome + "_cds.fasta")
    pseudo = {line[1:].split()[0] for line in cds.read_text().splitlines() if line.startswith(">") and "Pseudo" in line}
    return {name: seq for name, seq in _fasta(cds).items() if name not in rnas}, pseudo


def _translate(cds):
    from Bio.Seq import Seq
    return str(Seq(cds[:len(cds) - len(cds) % 3]).translate())


def check_annotation(out_dir, genome):
    """Problems with one genome's annotation; [] if plausible."""
    out_dir = Path(out_dir)
    problems = []
    files = {s: out_dir / (genome + s) for s in OUTPUT_SUFFIXES}
    missing = [str(p.name) for p in files.values() if not p.is_file()]
    if missing:
        return ["%s: missing output %s" % (genome, ", ".join(missing))]
    genes = set()
    for line in files["_annotation.gff"].read_text().splitlines():
        cols = line.split("\t")
        if len(cols) > 8 and cols[2] == "gene":
            for attr in cols[8].split(";"):
                if attr.startswith("Name="):
                    genes.add(attr[5:])
    for g in CANONICAL_GENES:
        if g not in genes:
            problems.append("%s: canonical gene %s not annotated" % (genome, g))
    if not MIN_GENES <= len(genes) <= MAX_GENES:
        problems.append("%s: %d genes annotated (expected %d-%d)" % (genome, len(genes), MIN_GENES, MAX_GENES))
    paragraphs = ms.canonical_paragraphs(files["_annotationWarnings.txt"].read_text()).split("\n\n")
    stopped = set()
    expected = EXPECTED_INTERNAL_STOPS.get(Path(genome).name)
    coding, pseudo = _genes(out_dir, genome)
    for gene, seq in coding.items():
        if "*" in _translate(seq).rstrip("*"):
            stopped.add(gene)
            if not any(PSEUDOGENE_LINE % gene in p and STOP_EXPLAINED in p for p in paragraphs):
                problems.append("%s: gene %s has an internal stop that the warnings don't explain" % (genome, gene))
    proteins = set(_fasta(files["_proteins.fasta"]))
    if proteins != set(coding) - pseudo:   # #302: pseudogenes have no protein, every other gene has one
        problems.append("%s: the proteins file should have every gene but the pseudogenes; it differs in %s"
                        % (genome, ", ".join(sorted(proteins ^ (set(coding) - pseudo)))))
    if expected is not None and stopped != expected:
        problems.append("%s: genes with an internal stop are %s; expected exactly %s"
                        % (genome, sorted(stopped) or "none", sorted(expected)))
    return problems


FLANK = 5               # codons either side of an internal stop that are compared with the reference's
MIN_FLANK_IDENTITY = 0.8


def _codons(cds):
    return [cds[i:i + 3] for i in range(0, len(cds) - 2, 3)]


def check_stops_against_reference(out_dir, genome, reference):
    """Each internal stop in `genome` must be one a SNP made, or that `reference` has too: the codons
    around it must be the reference gene's, in its reading frame. A stop anywhere else comes from a
    misplaced or out-of-frame model. Problems; [] if all explained. (#302: the pipeline's proteins were
    compared with its codons, but they no longer include the genes with stops.)"""
    genes, ref_genes = _genes(out_dir, genome)[0], _genes(out_dir, reference)[0]
    problems = []
    for name, cds in sorted(genes.items()):
        codons = _codons(cds.upper())
        if codons and codons[-1] in STOP_CODONS:
            codons.pop()
        stops = [i for i, codon in enumerate(codons) if codon in STOP_CODONS]
        if stops and name not in ref_genes:
            problems.append("%s: %s has an internal stop (aa %d) but %s has no %s" % (genome, name, stops[0] + 1, reference, name))
            continue
        ref = _codons(ref_genes.get(name, "").upper())
        for i in stops:
            around = [j for j in range(max(0, i - FLANK), min(len(codons), i + FLANK + 1)) if j != i]
            seen = "".join(codons[j] for j in around)

            def identity(shift):   # with `genome`'s codon j at the reference's j + shift: the start may have moved
                if min(around) + shift < 0 or max(around) + shift >= len(ref):
                    return 0
                there = "".join(ref[j + shift] for j in around)
                return sum(a == b for a, b in zip(seen, there)) / float(len(seen))
            if not around or max(identity(k) for k in range(-len(codons), len(ref) + 1)) < MIN_FLANK_IDENTITY:
                problems.append("%s: %s has an internal stop at aa %d where its codons aren't %s's: not a SNP"
                                % (genome, name, i + 1, reference))
    return problems


STOP_CODONS = ("TAA", "TAG", "TGA")
_COMPLEMENT = str.maketrans("ACGTN", "TGCAN")


def genome_sequence(genome):
    """The sequence of one of GENOMES, from where prepare_inputs gets it (so --outputs can use it)."""
    text = REFERENCE.read_text() if genome == GENOMES[0] else gzip.decompress(VAR_FIXTURE.read_bytes()).decode()
    return "".join(line.strip() for line in text.splitlines() if not line.startswith(">"))


def check_positions(out_dir, genome, sequence):
    """Genes whose positions in the GFF don't spell their sequence in the CDS file, pseudogenes
    included (#300: genes with an early stop on the minus strand were written at 4 bases). The GFF may
    have a stop codon that the CDS file lacks: the pipeline leaves out a stop it had to search for.
    A non-coding RNA must agree exactly (#304: on the minus strand it wasn't reversed). One known fault
    is let through: a pseudogene's positions lack its last 3 bases (#324). Problems; [] if all agree."""
    out_dir = Path(out_dir)
    exons, pseudo, rnas = {}, set(), set()
    for line in (out_dir / (genome + "_annotation.gff")).read_text().splitlines():
        cols = line.split("\t")
        if len(cols) > 8 and cols[2] == "lncRNA":
            rna = cols[8].split(";")[0][len("ID="):].rsplit("_mRNA", 1)[0]
            rnas.add(rna)
            exons[rna] = [(int(cols[3]), int(cols[4]), cols[6])]
        if len(cols) > 8 and cols[2] in ("CDS", "misc_feature"):
            gene = cols[8].split(";")[0][len("ID="):].rsplit("_cds", 1)[0]
            exons.setdefault(gene, []).append((int(cols[3]), int(cols[4]), cols[6]))
            if "Pseudo" in cols[8]:
                pseudo.add(gene)
    cds = {name: seq.upper() for name, seq in _fasta(out_dir / (genome + "_cds.fasta")).items()}
    problems = ["%s: %s is in only one of the GFF and the CDS file" % (genome, gene)
                for gene in sorted(set(exons) ^ set(cds))]
    for gene in sorted(set(exons) & set(cds)):
        parts = sorted(exons[gene])
        placed = "".join(sequence[start - 1:end] for start, end, _ in parts).upper()
        if parts[0][2] == "-":
            placed = placed.translate(_COMPLEMENT)[::-1]
        agrees = placed == cds[gene]
        if gene not in rnas:
            agrees = (agrees or (placed[:-3] == cds[gene] and placed[-3:] in STOP_CODONS)
                      or (gene in pseudo and placed == cds[gene][:-3]))
        if not agrees:
            problems.append("%s: %s's positions (%s, %s) hold %d bases that aren't its sequence (%d bases)"
                            % (genome, gene, ", ".join("%d-%d" % p[:2] for p in parts), parts[0][2],
                               len(placed), len(cds[gene])))
    return problems


def export_snp_fixture(out_dir, dest):
    """Merlin's GFF + CDS, gzipped byte-stably (no time or name in the header), as #68's input."""
    import io
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    written = []
    for s in ("_annotation.gff", "_cds.fasta"):
        src = Path(out_dir) / (GENOMES[0] + s)
        buf = io.BytesIO()
        with gzip.GzipFile(filename="", mode="wb", fileobj=buf, compresslevel=9, mtime=0) as gz:
            gz.write(src.read_bytes())
        target = dest / (src.name + ".gz")
        target.write_bytes(buf.getvalue())
        written.append(target)
    return written


# --- The genomes' folder (#160) ------------------------------------------------------------------
DECOYS = {GENOMES[0] + ".bak": b"an old copy of the genome\n",
          GENOMES[0] + "_notes.txt": b"notes on the genome\n"}
INPUTS_MODE = 0o555   # read-only while the batch runs; a scratch wrapper can set 0o755 to show the move
SNAPSHOTS = {}        # output folder -> {name: bytes} of its run's inputs/ before the batch


def snapshot(folder):
    """{name: bytes} of every file in `folder`."""
    return {q.name: q.read_bytes() for q in Path(folder).iterdir() if q.is_file()}


def check_inputs_untouched(inputs, out, before):
    """Problems if a file in `inputs` appeared, disappeared (moved into `out` or deleted) or changed
    since `before` (its snapshot), or if the window's scratch folder was left in `out` (#160)."""
    problems = ms.check_start_folder(inputs, out, before, "annotation")
    appeared = sorted(set(snapshot(inputs)) - set(before))
    if appeared:
        problems.append("written into the genomes' folder: %s" % ", ".join(appeared))
    return problems


# --- The run ------------------------------------------------------------------------------------
def run_once(run_dir, failing=False, window=None):
    """Run the real pipeline on both genomes (after broken.fasta if `failing`); return the output folder.
    With `window`, a dict, the batch runs through the real window instead (#141), which fills it in
    (see _batch_through_window)."""
    run_dir = Path(run_dir).resolve()
    inputs = prepare_inputs(run_dir / "inputs")
    if failing:
        inputs.insert(0, write_broken_genome(run_dir / "inputs"))
    ms.write_decoys(run_dir / "inputs", DECOYS)
    work, out = run_dir / "work", run_dir / "output"
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    # The pipeline, headless (#136): what the window passes, with no window.
    sys.path.insert(0, str(REPO / "src" / "scripts" / "utils"))
    import annotationpipeline
    settings = annotationpipeline.RunSettings(batch_dir=str(out), installation_directory=str(REPO) + "/",
                                              scratch_dir=str(work))
    started = time.time()
    folder = run_dir / "inputs"
    SNAPSHOTS[out] = snapshot(folder)
    folder.chmod(INPUTS_MODE)   # #160: nothing may be written beside the user's genomes
    try:
        if window is not None:
            _batch_through_window([str(p) for p in inputs], settings, window, start=folder)
        else:
            results = annotationpipeline.annotate_batch([str(p) for p in inputs], settings)
    finally:
        folder.chmod(0o755)
    if window is not None:
        print("annotation ran in %.0f s (through the window)" % (time.time() - started), flush=True)
        return out
    print("annotation ran in %.0f s" % (time.time() - started), flush=True)
    for r in results:
        print("genome %s: %s" % (r.name, "ok" if r.ok else "FAILED in stage %s" % r.stage))
    return out


# --- Through the window (#141): the batch on the window's worker thread --------------------------
WINDOW = REPO / "src" / "scripts" / "annotation" / "annotationQt.py"
TICK_MS = 50          # a timer on the window's (GUI) thread ticks this often while the batch runs
MAX_FROZEN_S = 2.0    # the longest the window may go without a tick: it repaints and answers (decision 2)


def check_window(window):
    """What the window reported for a --with-failing-sample --via-window run: its end-of-batch dialog
    says 2 of 3 completed, as a warning, and its timer kept ticking (#141). Returns problems."""
    problems = []
    dialog = window.get("dialog")
    if dialog is None:
        problems.append("the window showed no end-of-batch dialog")
    elif dialog[:2] != ["Warning", "Annotation finished"] or "2 of 3 samples completed" not in dialog[2]:
        problems.append("the window's dialog is %r, expected a Warning 'Annotation finished' saying "
                        "'2 of 3 samples completed'" % (dialog,))
    if window.get("max_gap", float("inf")) > MAX_FROZEN_S:
        problems.append("the window froze: its timer went %.1f s without a tick (at most %.1f s allowed; "
                        "%d ticks in all)" % (window.get("max_gap", float("inf")), MAX_FROZEN_S,
                                              window.get("ticks", 0)))
    return problems


def _batch_through_window(genomes, settings, window, start):
    """Run the batch as a user would: the genomes picked in the real window, the output folder
    entered, Run pressed from `start` (the folder GRACy was started from: the genomes' own, #160), and
    Qt's event loop running until the end-of-batch dialog. Fills `window` with that dialog (icon name,
    title, text) and how steadily the GUI thread ticked."""
    import importlib.util
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("annotationQt", str(WINDOW))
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
    ui.outputFolderEntry.setText(settings.batch_dir)
    ui.genomeFiles = list(genomes)        # what its file dialog does when the genomes are picked
    for g in genomes:
        ui.selectedFilesArea.append(os.path.basename(g))
    form.show()

    ticks = []
    timer = qt.QtCore.QTimer()
    timer.timeout.connect(lambda: ticks.append(time.monotonic()))
    timer.start(TICK_MS)
    qt.QtCore.QTimer.singleShot(0, ui.runButton.click)
    here = os.getcwd()
    os.chdir(str(start))
    try:
        app.exec_()
    finally:
        os.chdir(here)   # the harness's own paths (--golden) are relative to where it was started
    timer.stop()
    window["ticks"] = len(ticks)
    window["max_gap"] = max((b - a for a, b in zip(ticks, ticks[1:])), default=float("inf"))


RUNNER_FILES = ("_logFile.txt", "_tools.log", "batch_summary.txt")   # added by the runner (#49)


def fingerprints(out_dir, skip=()):
    """Fingerprints of the module's outputs; runner files and files of the genomes in `skip` (the
    deliberately failing one) are left out."""
    fp = ms.fingerprint_folder(out_dir)   # byte for byte (#246)
    return {rel: d for rel, d in fp.items()
            if not rel.endswith(RUNNER_FILES) and not rel.startswith(tuple(g + "_" for g in skip))}


# --- Per-genome failover (#49) -----------------------------------------------------------------
BROKEN = "broken.fasta"
FAILED_STAGE = "gene models"
# GRACy's input check refuses it before any tool runs (#225).
FAILED_ERROR = "error: GenomeFileError: %s is not a FASTA file: its first line doesn't start with '>'" % BROKEN


def write_broken_genome(folder):
    """A "genome" that isn't FASTA: annotation's input check refuses it (#225); before that,
    makeblastdb did (exit 1). Before #49 it crashed the whole batch (an IndexError on the empty BLAST
    output)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / BROKEN
    path.write_text("not a fasta file\nACGT\n")
    return path


def check_batch(out_dir, ok, failed):
    """Problems with the batch outcome: the summary's counts, and its warnings (#302: every pseudogene
    named, pointing to the warnings file); a FAILED marker naming the stage and the input check's
    GenomeFileError, and no annotation for each failed genome, no marker for the others. [] if as expected."""
    out_dir = Path(out_dir)
    problems = []
    summary = out_dir / "batch_summary.txt"
    text = summary.read_text() if summary.is_file() else "(no batch_summary.txt)"
    warned = {line.split(": ", 1)[0].strip(): line.split(": ", 1)[1]
              for line in text.partition("Completed with warnings:\n")[2].splitlines()}
    want = "%d of %d samples completed" % (len(ok), len(ok) + len(failed))
    want += ", %d with warnings." % len(warned) if warned else "."
    if text.splitlines()[0] != want:
        problems.append("batch summary says %r, expected %r" % (text.splitlines()[0], want))
    for g in ok:
        pseudo = _genes(out_dir, g)[1]
        warnings, _, where = warned.get(g, "").rpartition(" (see ")
        listed = [w.split(": ")[1].split(", ") for w in warnings.split("; ") if re.match(r"\d+ pseudogenes?: ", w)]
        if sorted(sum(listed, [])) != sorted(pseudo):
            problems.append("%s: the batch summary's pseudogenes are %s, the CDS file's %s"
                            % (g, listed or "none", sorted(pseudo) or "none"))
        if g in EXPECTED_WARNINGS and warnings != EXPECTED_WARNINGS[g]:
            problems.append("%s: the batch summary says %r, expected %r" % (g, warnings, EXPECTED_WARNINGS[g]))
        if warnings and not where.endswith("/" + g + "_annotationWarnings.txt)"):
            problems.append("%s: the batch summary points to %r, not the warnings file" % (g, where))
    for g in failed:
        marker = out_dir / (g + "_FAILED")
        text = marker.read_text() if marker.is_file() else ""
        if not text:
            problems.append("%s: no FAILED marker" % g)
        elif "stage: %s" % FAILED_STAGE not in text or FAILED_ERROR.replace(BROKEN, g) not in text:
            problems.append("%s: marker doesn't name stage %r and the input check's GenomeFileError"
                            % (g, FAILED_STAGE))
        for s in OUTPUT_SUFFIXES:
            if (out_dir / (g + s)).exists():
                problems.append("%s: failed but has %s in the output folder (an annotation file)" % (g, g + s))
    for g in ok:
        if (out_dir / (g + "_FAILED")).exists():
            problems.append("%s: has a FAILED marker" % g)
    return problems


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--run-dir", type=Path, default=None, help="default: a fresh folder under tests/_results")
    p.add_argument("--twice", action="store_true", help="run twice (fresh folders) and require identical output")
    p.add_argument("--golden", type=Path, default=None, help="manifest to compare against")
    p.add_argument("--record", type=Path, default=None, help="write the manifest here (after the checks pass)")
    p.add_argument("--outputs", type=Path, nargs="+", default=None,
                   help="check existing output folder(s) from an earlier run instead of running again")
    p.add_argument("--export-snp-fixture", type=Path, default=None,
                   help="copy Merlin's GFF + CDS (gzipped) here, as SNP-calling test input (#68)")
    p.add_argument("--with-failing-sample", action="store_true",
                   help="put a genome that isn't FASTA first: it must fail alone, the others still match (#49)")
    p.add_argument("--via-window", action="store_true",
                   help="with --with-failing-sample: run the batch through the real annotation window, "
                        "offscreen, and check its dialog and that it stayed responsive (#141)")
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
        (REPO / "tests" / "_results").mkdir(parents=True, exist_ok=True)  # absent in a fresh clone (gitignored)
        base = (args.run_dir.resolve() if args.run_dir else
                Path(tempfile.mkdtemp(prefix="smoke_annotation_%s_" % time.strftime("%Y%m%d_%H%M%S"),
                                      dir=str(DEFAULT_RESULTS))))
        base.mkdir(parents=True, exist_ok=True)
        print("run dir   : %s" % base, flush=True)
        outs = [run_once(base / ("run%d" % i), failing, window) for i in range(1, 3 if args.twice else 2)]

    status = 0
    if window is not None:
        problems = check_window(window)
        print("window    : %s; GUI timer ticked %d times, longest gap %.2f s" % (
            "ok (dialog '%s', 2 of 3)" % window["dialog"][1] if not problems else "FAILED",
            window["ticks"], window["max_gap"]))
        for line in problems:
            print("  - " + line)
        status |= bool(problems)
    for genome in GENOMES:
        problems = check_annotation(outs[0], genome)
        if genome not in EXPECTED_INTERNAL_STOPS:
            problems += check_stops_against_reference(outs[0], genome, GENOMES[0])
        if (outs[0] / (genome + "_annotation.gff")).is_file() and (outs[0] / (genome + "_cds.fasta")).is_file():
            problems += check_positions(outs[0], genome, genome_sequence(genome))
        print("%s: %s" % (genome, "plausible" if not problems else "IMPLAUSIBLE"))
        for line in problems:
            print("  - " + line)
        status |= bool(problems)
    fp = fingerprints(outs[0], failed)
    expected = {g + s for g in GENOMES for s in OUTPUT_SUFFIXES}
    if set(fp) != expected:
        print("unexpected output files: %s" % sorted(set(fp) ^ expected))
        status = 1
    runner_files = {g + s for g in GENOMES + tuple(failed) for s in ("_logFile.txt", "_tools.log")}
    runner_files |= {"batch_summary.txt"} | {g + "_FAILED" for g in failed}
    present = {q.name for q in Path(outs[0]).iterdir()}
    if present - set(fp) != runner_files:   # a failed genome's annotation files would show up here too
        print("unexpected runner files: %s" % sorted((present - set(fp)) ^ runner_files))
        status = 1
    problems = check_batch(outs[0], list(GENOMES), failed)
    for o in outs:
        if o in SNAPSHOTS:   # not with --outputs: there's no snapshot from before those runs
            problems += check_inputs_untouched(o.parent / "inputs", o, SNAPSHOTS[o])
    summary = Path(outs[0]) / "batch_summary.txt"
    print("batch     : %s" % (summary.read_text().strip().replace("\n", " | ") if summary.is_file() else "no summary"))
    for line in problems:
        print("  - " + line)
    status |= bool(problems)
    if args.twice or len(outs) > 1:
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
    if args.export_snp_fixture:
        if status:
            print("not exporting: checks failed")
        else:
            for dst in export_snp_fixture(outs[0], args.export_snp_fixture):
                print("exported  : %s" % dst)
    print("\nmanifest:")
    for rel in sorted(fp):
        print("  %s  %s" % (fp[rel], rel))
    return status


if __name__ == "__main__":
    sys.exit(main())
