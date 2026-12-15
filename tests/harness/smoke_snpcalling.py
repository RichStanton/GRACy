"""smoke_snpcalling.py — end-to-end smoke test of the SNP-calling module (#68), before #48 migrates it.

Calls the real pipeline, snpcallingpipeline.call_snps_batch (#135; before, it drove snpCallingQt.py
through module_smoke.py), with no window, on a two-sample batch
against the Merlin reference, with the Merlin GFF + CDS from the annotation module (#67, committed
in tests/fixtures/snpcalling/):
  merlin    testDataset/reads/merlin_{1,2}.fastq    - reads from the reference itself: ~no SNPs
  merlinVar testDataset/reads/merlinVar_{1,2}.fastq - Merlin + ~3,900 SNPs
--read-length N (#337) cuts both samples' reads to their first N bases (CI: 100) and applies the same
checks; there's no golden for it. Before #337 SNP calling cut 40 bases off every read, so 100-base reads
gave no SNPs at all.

Settings pinned: threads 4, base quality 30, deduplication Yes (lofreq's threshold depends on the
thread count, #63). --no-dedup runs Deduplication = No instead, against its own golden (#82):
tests/expected/smoke_snpcalling_nodedup.manifest.

Outputs per sample (#82, #73): VCF, _snpEffect.txt, _snpFreq.txt; <sample>_alignment_sorted.bam, the
BAM lofreq called from (duplicate-marked, with read groups, when deduplication is on), with its
.bam.bai index; and <sample>_snpTable.txt, one row per coding SNP in _snpEffect.txt. Every effect is worked out again from
the reference genome and its GFF (#330). The index is
fingerprinted as `samtools idxstats` (its bytes follow the BAM's, whose tied reads vary in order).

Sanity (thresholds fixed before the first real run was examined): merlin has at most 5 passing
SNVs; merlinVar recovers >= 95% of the truth set (tests/fixtures/snpcalling/merlinVar_vs_merlin_snps.tsv,
nucmer + show-snps -C of the merlinVar golden genome vs Merlin) with <= 5% of calls outside it.

Since the command-runner migration (#48) the module also writes <sample>_logFile.txt,
<sample>_tools.log and batch_summary.txt: none is fingerprinted (the golden predates them); the batch
summary is checked instead. --with-failing-sample puts a sample the input check rejects first (`broken`:
1,000 merlin pairs with one quality line cut short; #86, before which trim_galore rejected it): it must
fail alone in stage "input check" (broken_FAILED, no VCF/BAM/tables), the summary must say 2 of 3, and merlin and merlinVar must still
match the golden.

In every mode the run's inputs/ folder (the reference, its GFF/CDS, the broken sample) is read-only
while the batch runs, and no .fai may appear in it: the reference is indexed as a copy (#155).

--via-window (with --with-failing-sample, deduplication on) runs that batch through the real SNP calling
window instead, offscreen, on its worker thread (#140): the same settings chosen in its widgets, Run
pressed, and Qt's event loop run until the end-of-batch dialog, which must say 2 of 3 as a warning,
while a timer on the GUI thread kept ticking. The window is started from the run's work folder, which
must be empty afterwards: the window works in a fresh scratch folder inside the output folder (#341).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import module_smoke as ms  # noqa: E402

REPO = ms.REPO
FIXTURES = REPO / "tests" / "fixtures" / "snpcalling"
TRUTH = FIXTURES / "merlinVar_vs_merlin_snps.tsv"
MAX_REFERENCE_SNVS = 5
MIN_RECALL = 0.95
MAX_EXTRA_FRACTION = 0.05


# --- Pure parts ---------------------------------------------------------------------------------
def passing_snvs(vcf_path):
    """{(pos, ref, alt)} of records whose FILTER is PASS or '.'."""
    out = set()
    for line in Path(vcf_path).read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        cols = line.split("\t")
        if cols[6] in ("PASS", "."):
            for alt in cols[4].split(","):
                out.add((int(cols[1]), cols[3], alt))
    return out


def load_truth(path=TRUTH):
    truth = set()
    for line in Path(path).read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        pos, ref, alt = line.split("\t")
        truth.add((int(pos), ref, alt))
    return truth


def check_reference_sample(calls):
    if len(calls) > MAX_REFERENCE_SNVS:
        return ["merlin: %d passing SNVs (reads come from the reference itself; expected <= %d)"
                % (len(calls), MAX_REFERENCE_SNVS)]
    return []


def check_variant_sample(calls, truth):
    problems = []
    found = calls & truth
    recall = len(found) / float(len(truth)) if truth else 1.0
    if recall < MIN_RECALL:
        problems.append("merlinVar: %d of %d truth SNPs recovered (%.1f%%; expected >= %.0f%%)"
                        % (len(found), len(truth), 100 * recall, 100 * MIN_RECALL))
    extra = calls - truth
    if calls and len(extra) / float(len(calls)) > MAX_EXTRA_FRACTION:
        problems.append("merlinVar: %d of %d calls are outside the truth set (%.1f%%; expected <= %.0f%%)"
                        % (len(extra), len(calls), 100.0 * len(extra) / len(calls), 100 * MAX_EXTRA_FRACTION))
    return problems


# --- The run ------------------------------------------------------------------------------------
import gzip  # noqa: E402
import shutil  # noqa: E402
import time  # noqa: E402

READS = REPO / "testDataset" / "reads"
SAMPLES = ("merlin", "merlinVar")
OUTPUT_SUFFIXES = ("_SNPs.vcf", "_SNPs.vcf_snpEffect.txt", "_SNPs.vcf_snpFreq.txt", "_alignment_sorted.bam",
                   "_alignment_sorted.bam.bai", "_snpTable.txt")          # .bai and table since #82 / #73
RUNNER_SUFFIXES = ("_logFile.txt", "_tools.log")


def settings(dedup=True, threads=4):
    return {"numThreadsCombo": str(threads), "baseQualityCombo": "30", "deduplicationCombo": "Yes" if dedup else "No"}


def expected_outputs(samples, failed):
    """Every file the output folder should hold: results for the samples that completed, a FAILED
    marker for the others, logs for all, and the batch summary."""
    out = {s + x for s in samples for x in OUTPUT_SUFFIXES}
    out |= {s + x for s in list(samples) + list(failed) for x in RUNNER_SUFFIXES}
    return out | {s + "_FAILED" for s in failed} | {"batch_summary.txt"}


def check_bam_header(header, dedup):
    """#82: the delivered BAM is the one lofreq called from: picard's (read groups + MarkDuplicates)
    when deduplication is on, the plain sorted alignment when it's off."""
    marked = "\tID:MarkDuplicates" in header and "\n@RG\t" in "\n" + header
    if dedup and not marked:
        return ["the BAM has no read groups / MarkDuplicates record: not the BAM lofreq called from"]
    if not dedup and "MarkDuplicates" in header:
        return ["deduplication is off but the BAM went through MarkDuplicates"]
    return []


TABLE_HEADER = ["Gene", "PosGenome", "PosGene", "RefCodon", "AltCodon", "RefAA", "AltAA"]


def check_snp_table(table_path, effect_path, sample):
    """#73: the SNP table is delivered, headed by its 7 key columns and the sample's name, with one row
    per distinct coding SNP of the sample's _snpEffect.txt (keyed as buildTable.py keys them: gene,
    position, relative position, codons, AAs)."""
    table_path, effect_path = Path(table_path), Path(effect_path)
    if not table_path.is_file():
        return ["%s missing" % table_path.name]
    lines = table_path.read_text().splitlines()
    header = lines[0].rstrip("\t").split("\t") if lines else []
    if header != TABLE_HEADER + [sample]:
        return ["%s header is %s" % (table_path.name, header)]
    rows = [l for l in lines[1:] if l.strip()]
    keys = {tuple(f[i] for i in (0, 1, 3, 8, 9, 10, 11))
            for f in (l.split("\t") for l in effect_path.read_text().splitlines()[1:] if l.strip())}
    if len(rows) != len(keys):
        return ["%s has %d rows, %s has %d distinct coding SNPs" % (table_path.name, len(rows), effect_path.name, len(keys))]
    return []


EFFECT_HEADER = ["Gene", "Position", "Strand", "RelativePosition", "Frequency", "Coverage", "RefBase", "TargetBase",
                 "RefCodon", "TargetCodon", "RefAA", "TargetAA"]


def expected_effects(vcf_path, genome, gff_path):
    """{(gene, position, strand, place in the gene, the two bases, the two codons, their amino acids)} of
    the VCF's SNPs, worked out apart from the pipeline's code (#330): each gene is the list of its bases'
    genome positions, as it reads."""
    from Bio.Seq import Seq
    positions, strands, gene = {}, {}, None
    for line in Path(gff_path).read_text().splitlines():
        cols = line.split("\t")
        if len(cols) > 8 and cols[2] == "gene":
            gene = cols[8].split("Name=")[1].split(";")[0]
            strands[gene] = cols[6]
        elif len(cols) > 8 and cols[2] == "CDS":
            positions.setdefault(gene, set()).update(range(int(cols[3]), int(cols[4]) + 1))
    at = {}
    for gene, places in positions.items():
        positions[gene] = sorted(places, reverse=strands[gene] == "-")
        for n, pos in enumerate(positions[gene]):
            at.setdefault(pos, []).append((gene, n))
    out = set()
    for line in Path(vcf_path).read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        cols = line.split("\t")
        pos, changed = int(cols[1]), genome[:int(cols[1]) - 1] + cols[4] + genome[int(cols[1]):]
        for gene, n in at.get(pos, ()):
            codon = positions[gene][n - n % 3:n - n % 3 + 3]
            before, after = ("".join(g[p - 1] for p in codon).upper() for g in (genome, changed))
            ref, new = cols[3], cols[4]
            if strands[gene] == "-":
                before, after, ref, new = (str(Seq(x).complement()) for x in (before, after, ref, new))
            acids = tuple(str(Seq(c).translate()) if set(c) <= set("ACGT") else "N_containing_codon" for c in (before, after))
            out.add((gene, str(pos), strands[gene], str(n + 1), ref, new, before, after) + acids)
    return out


def check_effects(effect_path, vcf_path, genome, gff_path):
    """Problems with _snpEffect.txt: its column names, and every effect against expected_effects (#330:
    those in minus-strand genes with introns were wrong, and a gene's first and last base had none)."""
    name = Path(effect_path).name
    header, *lines = Path(effect_path).read_text().splitlines()
    problems = [] if header.split("\t") == EFFECT_HEADER else ["%s header is %s" % (name, header.split("\t"))]
    seen = {tuple(f[:4] + f[6:]) for f in (line.split("\t") for line in lines)}
    expected = expected_effects(vcf_path, genome, gff_path)
    for what, rows in (("missing or different", expected - seen), ("not expected", seen - expected)):
        if rows:
            problems.append("%s: %d of %d effects %s, such as %s" % (name, len(rows), len(expected), what,
                                                                     " ".join(sorted(rows)[0])))
    return problems


REFERENCE = REPO / "data" / "merlinReference" / "hcmv_genome.fasta"
GENOME = "merlin_reference.fasta"


def prepare_inputs(folder):
    """Genome + its GFF/CDS copied into `folder`, which run_once makes read-only for the run, as a
    shared reference folder can be: the pipeline indexes a copy, never the genome given (#155)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(str(REFERENCE), str(folder / GENOME))
    for s in ("_annotation.gff", "_cds.fasta"):
        (folder / (GENOME + s)).write_bytes(gzip.decompress((FIXTURES / (GENOME + s + ".gz")).read_bytes()))
    return folder / GENOME, folder / (GENOME + "_annotation.gff"), folder / (GENOME + "_cds.fasta")


def cut_reads(folder, length):
    """Both samples' reads cut to their first `length` bases (#337), in `folder`; returns it."""
    folder.mkdir(parents=True, exist_ok=True)
    for s in SAMPLES:
        for mate in (1, 2):
            name = "%s_%d.fastq" % (s, mate)
            with open(str(READS / name)) as src, open(str(folder / name), "w") as dst:
                for n, line in enumerate(src):
                    line = line.rstrip("\n")
                    dst.write((line[:length] if n % 4 in (1, 3) else line) + "\n")
    return folder


def run_once(run_dir, failing=False, dedup=True, window=None, threads=4, read_length=None):
    """Run the batch; return its output folder. With `window`, a dict, the batch runs through the
    real window instead (#140), which fills it in (see _batch_through_window). With `read_length`, the
    reads are cut to that many bases first (#337)."""
    run_dir = Path(run_dir).resolve()
    genome, gff, cds = prepare_inputs(run_dir / "inputs")
    reads = READS if read_length is None else cut_reads(run_dir / "reads", read_length)
    work, out = run_dir / "work", run_dir / "output"
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    # The pipeline, headless (#135): what the window passes, with no window.
    sys.path.insert(0, str(REPO / "src" / "scripts" / "utils"))
    import snpcallingpipeline
    pairs = [(str(reads / (s + "_1.fastq")), str(reads / (s + "_2.fastq"))) for s in SAMPLES]
    if failing:   # first, so the run also shows a failed sample doesn't leak into the next one
        pairs.insert(0, tuple(str(p) for p in write_broken_sample(run_dir / "inputs")))
    chosen = settings(dedup, threads)   # the window's dropdowns, as the earlier runs set them
    run_settings = snpcallingpipeline.RunSettings(
        threads=int(chosen["numThreadsCombo"]), base_quality=int(chosen["baseQualityCombo"]),
        deduplication=chosen["deduplicationCombo"] == "Yes", reference_fasta=str(genome),
        annotation_gff=str(gff), cds_fasta=str(cds), batch_dir=str(out),
        installation_directory=str(REPO) + "/", scratch_dir=str(work))
    started = time.time()
    inputs = run_dir / "inputs"
    inputs.chmod(0o555)   # #155: nothing may be written beside the user's reference
    try:
        if window is not None:
            _batch_through_window(pairs, chosen, run_settings, window)
        else:
            results = snpcallingpipeline.call_snps_batch(pairs, run_settings)
    finally:
        inputs.chmod(0o755)
    if window is not None:
        print("snp calling ran in %.0f s (through the window)" % (time.time() - started), flush=True)
        return out
    print("snp calling ran in %.0f s" % (time.time() - started), flush=True)
    for r in results:
        print("sample %s: %s" % (r.name, "ok" if r.ok else "FAILED in stage %s" % r.stage))
    return out


# --- Through the window (#140): the batch on the window's worker thread --------------------------
WINDOW = REPO / "src" / "scripts" / "snpCalling" / "snpCallingQt.py"
TICK_MS = 50          # a timer on the window's (GUI) thread ticks this often while the batch runs
MAX_FROZEN_S = 2.0    # the longest the window may go without a tick: it repaints and answers


def check_window(window):
    """What the window reported for a --with-failing-sample --via-window run: its end-of-batch dialog
    says 2 of 3 completed, as a warning, and its timer kept ticking (#140). Returns problems."""
    problems = []
    dialog = window.get("dialog")
    if dialog is None:
        problems.append("the window showed no end-of-batch dialog")
    elif dialog[:2] != ["Warning", "SNP calling finished"] or "2 of 3 samples completed" not in dialog[2]:
        problems.append("the window's dialog is %r, expected a Warning 'SNP calling finished' saying "
                        "'2 of 3 samples completed'" % (dialog,))
    if window.get("max_gap", float("inf")) > MAX_FROZEN_S:
        problems.append("the window froze: its timer went %.1f s without a tick (at most %.1f s allowed; "
                        "%d ticks in all)" % (window.get("max_gap", float("inf")), MAX_FROZEN_S,
                                              window.get("ticks", 0)))
    return problems


def _batch_through_window(pairs, chosen, settings, window):
    """Run the batch as a user would: the pairs picked in the real window, the dropdowns set to
    `chosen` and the file entries to `settings`' files, Run pressed from the work folder (as from the folder
    GRACy was started from; the window makes its own scratch folder, #341), and Qt's event loop running until the
    end-of-batch dialog. Fills `window` with that dialog (icon name, title, text) and how steadily the
    GUI thread ticked."""
    import importlib.util
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("snpCallingQt", str(WINDOW))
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
    for name, text in sorted(chosen.items()):
        combo = getattr(ui, name)
        combo.setCurrentText(text)
        if combo.currentText() != text:
            raise RuntimeError("the window's %s has no %r" % (name, text))
    for entry, text in ((ui.genomeFileEntry, settings.reference_fasta), (ui.annotationFileEntry, settings.annotation_gff),
                        (ui.cdsFileEntry, settings.cds_fasta), (ui.outputFolderEntry, settings.batch_dir)):
        entry.setText(text)
    ui.onlyfiles = list(pairs)          # what its file dialog does when the pairs are picked
    for a, _ in pairs:
        ui.selectedFilesArea.append(qt.get_prefix(os.path.basename(a)))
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
import re  # noqa: E402
import subprocess  # noqa: E402

SAMTOOLS = REPO / "src" / "condaCurrent" / "bin" / "samtools"   # #194
DROP = [r"^##fileDate="]                                       # the VCF's run date
REPLACE = [
    (r"lofreq2_call_parallel\w+", "lofreq2_call_parallel<TMP>"),  # lofreq's random temp folder
    (r"(?m)^(##bcftools_\w+Command=.*); Date=.*$", r"\1; Date=<DATE>"),  # bcftools concat's run time (lofreq 2.1.5, #198)
    (re.escape(str(REPO)), "<REPO>"),                          # e.g. read paths in the BAM's @PG lines
]


def _bam_as_sam(path):
    return subprocess.run([str(SAMTOOLS), "view", "-h", str(path)], stdout=subprocess.PIPE,
                          check=True, universal_newlines=True).stdout


RUNNER_FILES = ("_logFile.txt", "_tools.log", "batch_summary.txt")   # added by the runner (#48)


def _bai_as_idxstats(path):
    """An index's per-contig mapped/unmapped counts, read through it (`samtools idxstats` on its BAM)."""
    bam = str(path)[:-len(".bai")]
    return subprocess.run([str(SAMTOOLS), "idxstats", bam], stdout=subprocess.PIPE,
                          check=True, universal_newlines=True).stdout


def fingerprints(out_dir, skip=()):
    """Output fingerprints: run folder, date and lofreq's temp name normalised; BAMs compared as
    header + sorted records (multi-threaded bowtie2 emits tied reads in varying order). Runner files
    and files of the samples in `skip` (the deliberately failing one) are left out."""
    out_dir = Path(out_dir).resolve()
    def folder(extra=()):
        return ms.fingerprint_folder(out_dir, run_dirs=[out_dir.parent], drop=DROP, replace=REPLACE + list(extra),
                                     converters={".bam": _bam_as_sam, ".bam.bai": _bai_as_idxstats},
                                     canonical={".bam": ms.canonical_sam})
    fp = folder()
    for sample in SAMPLES:   # each sample's files again, with its own internal names put back (#341)
        fp.update((rel, d) for rel, d in folder(old_names(sample)).items() if rel.startswith(sample + "_"))
    return {rel: d for rel, d in fp.items()
            if not rel.endswith(RUNNER_FILES) and not rel.startswith(tuple(s + "_" for s in skip))}


def old_names(sample):
    """Since #341 the tools see plain names in the sample's temp folder (sample_tempFolder/sample_…),
    and the BAM's @PG lines and lofreq's ##source line name those files. Before, they were named after the
    sample, as the goldens hold them: put those names back, so a change of names alone changes no golden."""
    return [(r"\bsample_tempFolder/sample_", sample + "_4864985345_tempFolder/" + sample + "_"),
            (r"\bsample_tempFolder/", sample + "_4864985345_tempFolder/")]


# --- Per-sample failover (#48) -----------------------------------------------------------------
BROKEN = "broken"
BROKEN_READS, BROKEN_RECORD = 1000, 500     # pairs taken from merlin; record whose quality is cut
FAILED_STAGE = "input check"   # #86: caught before any tool reads the reads
FAILED_ERROR = ("error: FastqError: broken_1.fastq: record 501 has a quality line of length 140 "
                "but a sequence of length 150")


def check_inputs_untouched(run_dir):
    """Problems if the run wrote into its inputs folder (#155: samtools faidx put <genome>.fai beside
    the user's reference). [] if it wrote nothing there."""
    inputs = Path(run_dir) / "inputs"
    written = sorted(q.name for q in inputs.iterdir() if q.name.endswith(".fai")) if inputs.is_dir() else []
    return ["%s: written into the inputs folder (#155)" % name for name in written]


def check_start_folder_empty(run_dir):
    """--via-window: the window is started from the run's work folder, as GRACy from the user's folder,
    and works in a fresh scratch folder inside the output folder (#341). Problems if anything is left in
    the work folder, e.g. a failed sample's temp folder."""
    left = sorted(q.name for q in (Path(run_dir) / "work").iterdir())
    return ["left in the folder the window was started from (#341): %s" % ", ".join(left)] if left else []


def write_broken_sample(folder):
    """broken_{1,2}.fastq: the first 1,000 merlin pairs with one quality line 10 characters short of
    its read. The input check rejects it before any tool reads it, so the sample fails in stage
    "input check" (#86; before, cutadapt inside trim_galore rejected it at quality filtering)."""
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
                   help="put a sample the input check rejects first: it must fail alone, the others still match (#48, #86)")
    p.add_argument("--no-dedup", action="store_true",
                   help="Deduplication = No (#82); compare with tests/expected/smoke_snpcalling_nodedup.manifest")
    p.add_argument("--via-window", action="store_true",
                   help="with --with-failing-sample: run the batch through the real SNP calling window, "
                        "offscreen, and check its dialog and that it stayed responsive (#140)")
    p.add_argument("--threads", type=int, default=4,
                   help="lofreq --pp-threads and bowtie2 -p (default 4, the golden's; #198 runs 1 too)")
    p.add_argument("--read-length", type=int, default=None,
                   help="cut both samples' reads to this many bases first, e.g. 100 (#337); the same checks, no golden")
    args = p.parse_args(argv)
    if args.read_length is not None and (args.golden or args.record or args.via_window or args.outputs):
        p.error("--read-length runs its own batch and has no golden: not with --golden, --record, --via-window "
                "or --outputs")
    if args.threads != 4 and (args.golden or args.record or args.via_window):
        p.error("--threads %d: the golden was recorded at 4 threads; compare runs at other counts by their VCFs" % args.threads)
    if args.via_window and not args.with_failing_sample:
        p.error("--via-window checks the --with-failing-sample batch's dialog; give both")
    if args.via_window and args.no_dedup:
        p.error("--via-window runs with deduplication on; a window test checks the dropdown's value")
    if args.via_window and args.outputs:
        p.error("--via-window runs the batch; it can't check --outputs from an earlier run")
    dedup = not args.no_dedup
    window = {} if args.via_window else None
    failing = args.with_failing_sample
    failed = [BROKEN] if failing else []

    if args.outputs:
        outs = [o.resolve() for o in args.outputs]
        print("checking existing outputs: %s" % ", ".join(map(str, outs)))
    else:
        (REPO / "tests" / "_results").mkdir(parents=True, exist_ok=True)  # absent in a fresh clone (gitignored)
        base = (args.run_dir.resolve() if args.run_dir else
                Path(tempfile.mkdtemp(prefix="smoke_snpcalling_%s_" % time.strftime("%Y%m%d_%H%M%S"),
                                      dir=str(REPO / "tests" / "_results"))))
        base.mkdir(parents=True, exist_ok=True)
        print("run dir   : %s" % base, flush=True)
        outs = [run_once(base / ("run%d" % i), failing, dedup, window, args.threads, args.read_length)
                for i in range(1, 3 if args.twice else 2)]

    status = 0
    if window is not None:
        problems = check_window(window)
        print("window    : %s" % ("ok (dialog '%s', 2 of 3; GUI timer ticked %d times, longest gap %.2f s)"
                                  % (window["dialog"][1], window["ticks"], window["max_gap"])
                                  if not problems else "FAILED"))
        for line in problems:
            print("  - " + line)
        status |= bool(problems)
    expected = expected_outputs(SAMPLES, failed)
    problems = check_batch(outs[0], list(SAMPLES), failed)
    for o in outs:
        problems += check_inputs_untouched(o.parent)
        if window is not None:
            problems += check_start_folder_empty(o.parent)
    summary = outs[0] / "batch_summary.txt"
    print("batch     : %s" % (summary.read_text().strip().replace("\n", " | ") if summary.is_file() else "no summary"))
    for line in problems:
        print("  - " + line)
    status |= bool(problems)
    present = {q.name for q in outs[0].iterdir()}
    if present != expected:
        print("unexpected output files: %s" % sorted(present ^ expected))
        status = 1
    else:
        ref_calls = passing_snvs(outs[0] / "merlin_SNPs.vcf")
        var_calls = passing_snvs(outs[0] / "merlinVar_SNPs.vcf")
        truth = load_truth()
        problems = check_reference_sample(ref_calls) + check_variant_sample(var_calls, truth)
        reference = "".join(line for line in REFERENCE.read_text().splitlines() if not line.startswith(">"))
        for s in SAMPLES:
            effects = outs[0] / (s + "_SNPs.vcf_snpEffect.txt")
            problems += ["%s: %s" % (s, p) for p in check_effects(
                effects, outs[0] / (s + "_SNPs.vcf"), reference, outs[0].parent / "inputs" / (GENOME + "_annotation.gff"))]
            print("%-9s : %d effects checked" % (s, len(effects.read_text().splitlines()) - 1))
            header = subprocess.run([str(SAMTOOLS), "view", "-H", str(outs[0] / (s + "_alignment_sorted.bam"))],
                                    stdout=subprocess.PIPE, check=True, universal_newlines=True).stdout
            problems += ["%s: %s" % (s, p) for p in check_bam_header(header, dedup)]
            problems += ["%s: %s" % (s, p) for p in check_snp_table(outs[0] / (s + "_snpTable.txt"),
                                                                    outs[0] / (s + "_SNPs.vcf_snpEffect.txt"), s)]
            table = outs[0] / (s + "_snpTable.txt")
            print("%-9s : deduplication %s; snpTable %s rows" % (s, "Yes" if dedup else "No",
                  len(table.read_text().splitlines()) - 1 if table.is_file() else "no"))
        print("merlin    : %d passing SNVs" % len(ref_calls))
        print("merlinVar : %d passing SNVs; %d/%d truth SNPs recovered; %d outside the truth set"
              % (len(var_calls), len(var_calls & truth), len(truth), len(var_calls - truth)))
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
