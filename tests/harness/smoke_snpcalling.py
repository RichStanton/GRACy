"""smoke_snpcalling.py — end-to-end smoke test of the SNP-calling module (#68), before #48 migrates it.

Drives the real snpCallingQt.py headless (shared driver: module_smoke.py) on a two-sample batch
against the Merlin reference, with the Merlin GFF + CDS from the annotation module (#67, committed
in tests/fixtures/snpcalling/):
  merlin    testDataset/reads/merlin_{1,2}.fastq    - reads from the reference itself: ~no SNPs
  merlinVar testDataset/reads/merlinVar_{1,2}.fastq - Merlin + ~3,900 SNPs
Settings pinned: threads 4, base quality 30, deduplication Yes (lofreq's threshold depends on the
thread count, #63).

Sanity (thresholds fixed before the first real run was examined): merlin has at most 5 passing
SNVs; merlinVar recovers >= 95% of the truth set (tests/fixtures/snpcalling/merlinVar_vs_merlin_snps.tsv,
nucmer + show-snps -C of the merlinVar golden genome vs Merlin) with <= 5% of calls outside it.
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
SETTINGS = {"numThreadsCombo": "4", "baseQualityCombo": "30", "deduplicationCombo": "Yes"}
REFERENCE = REPO / "data" / "merlinReference" / "hcmv_genome.fasta"
GENOME = "merlin_reference.fasta"


def prepare_inputs(folder):
    """Genome + its GFF/CDS copied into `folder` (samtools faidx writes an index next to the genome)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(str(REFERENCE), str(folder / GENOME))
    for s in ("_annotation.gff", "_cds.fasta"):
        (folder / (GENOME + s)).write_bytes(gzip.decompress((FIXTURES / (GENOME + s + ".gz")).read_bytes()))
    return folder / GENOME, folder / (GENOME + "_annotation.gff"), folder / (GENOME + "_cds.fasta")


def run_once(run_dir):
    run_dir = Path(run_dir).resolve()
    genome, gff, cds = prepare_inputs(run_dir / "inputs")
    work, out = run_dir / "work", run_dir / "output"
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    mod = ms.load_module("snpCalling/snpCallingQt.py")
    app, ui, shown = ms.make_widget(mod)
    ui.onlyfiles = [(str(READS / (s + "_1.fastq")), str(READS / (s + "_2.fastq"))) for s in SAMPLES]
    ui.selectedFilesArea.setPlainText("\n".join(SAMPLES))
    ui.genomeFileEntry.setText(str(genome))
    ui.annotationFileEntry.setText(str(gff))
    ui.cdsFileEntry.setText(str(cds))
    ui.outputFolderEntry.setText(str(out))
    for combo, value in SETTINGS.items():
        getattr(ui, combo).setCurrentText(value)
        assert getattr(ui, combo).currentText() == value, combo
    started = time.time()
    with ms.chdir(work):
        ui.runTool()
    app.processEvents()
    print("snp calling ran in %.0f s" % (time.time() - started), flush=True)
    for text in shown:
        print("module dialog: %s" % text)
    return out


# --- Fingerprints -------------------------------------------------------------------------------
import re  # noqa: E402
import subprocess  # noqa: E402

SAMTOOLS = REPO / "src" / "conda" / "bin" / "samtools"
DROP = [r"^##fileDate="]                                       # the VCF's run date
REPLACE = [
    (r"lofreq2_call_parallel\w+", "lofreq2_call_parallel<TMP>"),  # lofreq's random temp folder
    (re.escape(str(REPO)), "<REPO>"),                          # e.g. read paths in the BAM's @PG lines
]


def _bam_as_sam(path):
    return subprocess.run([str(SAMTOOLS), "view", "-h", str(path)], stdout=subprocess.PIPE,
                          check=True, universal_newlines=True).stdout


def fingerprints(out_dir):
    """Output fingerprints: run folder, date and lofreq's temp name normalised; BAMs compared as
    header + sorted records (multi-threaded bowtie2 emits tied reads in varying order)."""
    out_dir = Path(out_dir).resolve()
    return ms.fingerprint_folder(out_dir, run_dirs=[out_dir.parent], drop=DROP, replace=REPLACE,
                                 converters={".bam": _bam_as_sam}, canonical={".bam": ms.canonical_sam})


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
                Path(tempfile.mkdtemp(prefix="smoke_snpcalling_%s_" % time.strftime("%Y%m%d_%H%M%S"),
                                      dir=str(REPO / "tests" / "_results"))))
        base.mkdir(parents=True, exist_ok=True)
        print("run dir   : %s" % base, flush=True)
        outs = [run_once(base / ("run%d" % i)) for i in range(1, 3 if args.twice else 2)]

    status = 0
    expected = {s + suffix for s in SAMPLES for suffix in
                ("_SNPs.vcf", "_SNPs.vcf_snpEffect.txt", "_SNPs.vcf_snpFreq.txt", "_alignment_sorted.bam")}
    present = {q.name for q in outs[0].iterdir()}
    if present != expected:
        print("unexpected output files: %s" % sorted(present ^ expected))
        status = 1
    else:
        ref_calls = passing_snvs(outs[0] / "merlin_SNPs.vcf")
        var_calls = passing_snvs(outs[0] / "merlinVar_SNPs.vcf")
        truth = load_truth()
        problems = check_reference_sample(ref_calls) + check_variant_sample(var_calls, truth)
        print("merlin    : %d passing SNVs" % len(ref_calls))
        print("merlinVar : %d passing SNVs; %d/%d truth SNPs recovered; %d outside the truth set"
              % (len(var_calls), len(var_calls & truth), len(truth), len(var_calls - truth)))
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
    print("\nmanifest:")
    for rel in sorted(fp):
        print("  %s  %s" % (fp[rel], rel))
    return status


if __name__ == "__main__":
    sys.exit(main())
