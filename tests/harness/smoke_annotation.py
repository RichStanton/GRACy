"""smoke_annotation.py — end-to-end smoke test of the annotation module (#67), before #49 migrates it.

Calls the real pipeline, annotationpipeline.annotate_batch (#136; before, it drove annotationQt.py
through module_smoke.py), with no window, on a two-genome batch:
  merlin_reference.fasta  - data/merlinReference/hcmv_genome.fasta (the Merlin reference)
  merlinVar_genome.fasta  - the merlinVar golden genome (Merlin + ~3,900 SNPs), from
                            tests/fixtures/annotation/merlinVar_genome.fasta.gz
and checks its outputs (per genome: _annotation.gff, _cds.fasta, _proteins.fasta,
_annotationWarnings.txt) for plausibility and against a golden manifest.

The module writes features in os.listdir() order of its protein models, which depends on the
filesystem, so outputs are compared in canonical form (GFF lines and FASTA records sorted, warning
paragraphs sorted): the content must match exactly, the order may not.

Usage (bundled interpreter; ~11 minutes per genome, so ~22 per run):
  bash tests/harness/smoke_annotation.sh                       # run, check plausibility, print manifest
  bash tests/harness/smoke_annotation.sh --twice               # determinism: two runs must match
  bash tests/harness/smoke_annotation.sh --golden tests/expected/smoke_annotation.manifest
  bash tests/harness/smoke_annotation.sh --record tests/expected/smoke_annotation.manifest
  ... --export-snp-fixture tests/fixtures/snpcalling   # Merlin GFF + CDS for #68 (gzipped)
  bash tests/harness/smoke_annotation.sh --with-failing-sample --golden tests/expected/smoke_annotation.manifest

Since the command-runner migration (#49) the module also writes <genome>_logFile.txt,
<genome>_tools.log and batch_summary.txt: none is fingerprinted (the golden predates them); the
batch summary is checked instead. --with-failing-sample puts a genome makeblastdb rejects
(broken.fasta, not FASTA) first in the batch: it must fail alone in stage "gene models"
(broken.fasta_FAILED, no annotation files), the summary must say 2 of 3, and the two real genomes
must still match the golden.
"""

import argparse
import gzip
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
CANONICAL = {".gff": ms.canonical_lines, ".fasta": ms.canonical_fasta, "_annotationWarnings.txt": ms.canonical_paragraphs}
DEFAULT_RESULTS = REPO / "tests" / "_results"

# Sanity: well-known HCMV genes that must be annotated in any complete genome, and a plausible
# gene count (the Merlin reference gives 174 gene features).
CANONICAL_GENES = ("UL54", "UL55", "UL75", "UL83", "UL97", "UL123", "US28")
MIN_GENES, MAX_GENES = 150, 200
STOP_EXPLAINED = "interrupted by a stop codon"
# Genomes whose internal-stop genes are known exactly. Maintainer, 2026-12-05: a stop in UL128 is
# expected for the Merlin reference genome. Other genomes (merlinVar) only need every stop explained
# in the warnings file, since their SNPs could legitimately create others.
EXPECTED_INTERNAL_STOPS = {"merlin_reference.fasta": {"UL128"}}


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
    for name, seq in _fasta(files["_proteins.fasta"]).items():
        if "*" in seq.rstrip("*"):
            gene = name.split("_")[0]
            stopped.add(gene)
            # For the reference, every stop must also be reported in the warnings. Other genomes are
            # checked against the reference instead (check_stops_against_reference): the module
            # doesn't word every warning the same way for genes whose model it refined.
            explained = any(("gene %s!" % gene) in p and STOP_EXPLAINED in p for p in paragraphs)
            if expected is not None and not explained:
                problems.append("%s: protein %s has an internal stop that the warnings don't explain" % (genome, name))
    if expected is not None and stopped != expected:
        problems.append("%s: genes with an internal stop are %s; expected exactly %s"
                        % (genome, sorted(stopped) or "none", sorted(expected)))
    return problems


def check_stops_against_reference(out_dir, genome, reference):
    """Each internal stop in `genome` must be inherited from `reference` (same stop there) or sit at
    a codon that differs from the reference's, i.e. a SNP made it. Problems; [] if all explained."""
    out_dir = Path(out_dir)
    prot, cds = _fasta(out_dir / (genome + "_proteins.fasta")), _fasta(out_dir / (genome + "_cds.fasta"))
    ref_prot, ref_cds = _fasta(out_dir / (reference + "_proteins.fasta")), _fasta(out_dir / (reference + "_cds.fasta"))
    problems = []
    for name, seq in sorted(prot.items()):
        core = seq.rstrip("*")
        for i, aa in enumerate(core):
            if aa != "*":
                continue
            if name not in ref_prot:
                problems.append("%s: %s has an internal stop (aa %d) but %s has no %s" % (genome, name, i + 1, reference, name))
                break
            inherited = i < len(ref_prot[name]) and ref_prot[name][i] == "*"
            codon, ref_codon = cds.get(name, "")[3 * i:3 * i + 3], ref_cds.get(name, "")[3 * i:3 * i + 3]
            if not inherited and (not codon or codon == ref_codon):
                problems.append("%s: %s has an internal stop at aa %d where its codon (%s) matches %s's (%s): not a SNP"
                                % (genome, name, i + 1, codon or "?", reference, ref_codon or "?"))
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


# --- The run ------------------------------------------------------------------------------------
def run_once(run_dir, failing=False):
    """Run the real pipeline on both genomes (after broken.fasta if `failing`); return the output folder."""
    run_dir = Path(run_dir).resolve()
    inputs = prepare_inputs(run_dir / "inputs")
    if failing:
        inputs.insert(0, write_broken_genome(run_dir / "inputs"))
    work, out = run_dir / "work", run_dir / "output"
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    # The pipeline, headless (#136): what the window passes, with no window.
    sys.path.insert(0, str(REPO / "src" / "scripts" / "utils"))
    import annotationpipeline
    settings = annotationpipeline.RunSettings(batch_dir=str(out), installation_directory=str(REPO) + "/",
                                              scratch_dir=str(work))
    started = time.time()
    results = annotationpipeline.annotate_batch([str(p) for p in inputs], settings)
    print("annotation ran in %.0f s" % (time.time() - started), flush=True)
    for r in results:
        print("genome %s: %s" % (r.name, "ok" if r.ok else "FAILED in stage %s" % r.stage))
    return out


RUNNER_FILES = ("_logFile.txt", "_tools.log", "batch_summary.txt")   # added by the runner (#49)


def fingerprints(out_dir, skip=()):
    """Fingerprints of the module's outputs; runner files and files of the genomes in `skip` (the
    deliberately failing one) are left out."""
    fp = ms.fingerprint_folder(out_dir, canonical=CANONICAL)
    return {rel: d for rel, d in fp.items()
            if not rel.endswith(RUNNER_FILES) and not rel.startswith(tuple(g + "_" for g in skip))}


# --- Per-genome failover (#49) -----------------------------------------------------------------
BROKEN = "broken.fasta"
FAILED_STAGE, FAILED_TOOL = "gene models", "makeblastdb"


def write_broken_genome(folder):
    """A "genome" that isn't FASTA: makeblastdb rejects it (exit 1) at the first locus. Before #49
    that crashed the whole batch (an IndexError on the empty BLAST output)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / BROKEN
    path.write_text("not a fasta file\nACGT\n")
    return path


def check_batch(out_dir, ok, failed):
    """Problems with the batch outcome: the summary's count, a FAILED marker naming stage and tool
    and no annotation for each failed genome, no marker for the others. [] if as expected."""
    out_dir = Path(out_dir)
    problems = []
    summary = out_dir / "batch_summary.txt"
    want = "%d of %d samples completed." % (len(ok), len(ok) + len(failed))
    first = summary.read_text().splitlines()[0] if summary.is_file() else "(no batch_summary.txt)"
    if first != want:
        problems.append("batch summary says %r, expected %r" % (first, want))
    for g in failed:
        marker = out_dir / (g + "_FAILED")
        text = marker.read_text() if marker.is_file() else ""
        if not text:
            problems.append("%s: no FAILED marker" % g)
        elif "stage: %s" % FAILED_STAGE not in text or "tool: %s" % FAILED_TOOL not in text:
            problems.append("%s: marker doesn't name stage %r and tool %s" % (g, FAILED_STAGE, FAILED_TOOL))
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
                   help="put a genome makeblastdb rejects first: it must fail alone, the others still match (#49)")
    args = p.parse_args(argv)
    failing = args.with_failing_sample
    failed = [BROKEN] if failing else []

    if args.outputs:
        outs = [o.resolve() for o in args.outputs]
        print("checking existing outputs: %s" % ", ".join(map(str, outs)))
    else:
        base = (args.run_dir.resolve() if args.run_dir else
                Path(tempfile.mkdtemp(prefix="smoke_annotation_%s_" % time.strftime("%Y%m%d_%H%M%S"),
                                      dir=str(DEFAULT_RESULTS))))
        base.mkdir(parents=True, exist_ok=True)
        print("run dir   : %s" % base, flush=True)
        outs = [run_once(base / ("run%d" % i), failing) for i in range(1, 3 if args.twice else 2)]

    status = 0
    for genome in GENOMES:
        problems = check_annotation(outs[0], genome)
        if genome not in EXPECTED_INTERNAL_STOPS:
            problems += check_stops_against_reference(outs[0], genome, GENOMES[0])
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
