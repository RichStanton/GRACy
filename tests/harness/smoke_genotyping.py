"""smoke_genotyping.py — end-to-end smoke test of the genotyping module (#66), before #47 migrates it.

Drives the real genotypingQt.py headless (shared driver: module_smoke.py) on a two-sample batch:
  merlin    testDataset/reads/merlin_{1,2}.fastq    - reads from the Merlin reference itself
  merlinVar testDataset/reads/merlinVar_{1,2}.fastq - Merlin + ~3,900 SNPs
with the module's defaults (k-mer DB mainDB_seqs_filtered.txt, minimum genotype frequency 0.02,
minimum reads 10, threads 8), then its Plot action on the two IDCards.

Outputs: <sample>_1_IDCard.txt (genotype calls for 13 hypervariable genes), <sample>_1_logFile.txt
(run times "at HH:MM" normalised away) and genotypes.png.

Sanity (thresholds fixed before the first real run was examined), against Merlin's genotypes in
src/scripts/genotyping/fastaFiles/geneClassification.fasta: merlin must have Merlin's genotype as
the top call in all 13 genes; merlinVar in at least 11 of 13 (its SNPs can break some 17-mers).

Memory: each `jellyfish count -m 17 -s 6G` peaks at ~9.3 GB resident (measured on merlin_1.fastq,
2026-12-05; 9.7 GB RAM + 10 GB swap here). Run nothing else heavy alongside. ~5 min per run.

Usage (bundled interpreter):
  bash tests/harness/smoke_genotyping.sh                       # run, check plausibility, print manifest
  bash tests/harness/smoke_genotyping.sh --twice               # determinism: two runs must match
  bash tests/harness/smoke_genotyping.sh --golden tests/expected/smoke_genotyping.manifest
  bash tests/harness/smoke_genotyping.sh --record tests/expected/smoke_genotyping.manifest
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


def check_merlin_sample(calls):
    return ["merlin: " + d for d in _disagreements(calls)]


def check_variant_sample(calls):
    off = _disagreements(calls)
    agree = len(MERLIN_GENOTYPES) - len(off)
    if agree < MIN_VARIANT_AGREEMENT:
        return ["merlinVar: Merlin's genotype is the top call in %d of %d genes (expected >= %d)"
                % (agree, len(MERLIN_GENOTYPES), MIN_VARIANT_AGREEMENT)] + ["merlinVar: " + d for d in off]
    return []


REPLACE = [(r"(?m) at \d\d:\d\d$", " at <TIME>")]                # the log's "started/ended at HH:MM"


def fingerprints(out_dir):
    out_dir = Path(out_dir).resolve()
    return ms.fingerprint_folder(out_dir, run_dirs=[out_dir.parent], replace=REPLACE)


# --- The run ------------------------------------------------------------------------------------
import time  # noqa: E402

READS = REPO / "testDataset" / "reads"
SAMPLES = ("merlin", "merlinVar")
PLOT_NAME = "genotypes"
EXPECTED_OUTPUTS = {s + "_1" + suffix for s in SAMPLES for suffix in ("_IDCard.txt", "_logFile.txt")} | {PLOT_NAME + ".png"}


def run_once(run_dir):
    run_dir = Path(run_dir).resolve()
    work, out = run_dir / "work", run_dir / "output"
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    mod = ms.load_module("genotyping/genotypingQt.py")
    app, ui, shown = ms.make_widget(mod)
    ui.onlyfiles = [(str(READS / (s + "_1.fastq")), str(READS / (s + "_2.fastq"))) for s in SAMPLES]
    ui.selectedFilesArea.setPlainText("\n".join(SAMPLES))
    ui.outputFolderEntry.setText(str(out))
    started = time.time()
    with ms.chdir(work):
        ui.runGenotyping()
        app.processEvents()
        print("genotyping ran in %.0f s" % (time.time() - started), flush=True)
        # Plot: the module asks for the IDCards (file dialog) and a plot name (input dialog).
        cards = sorted(str(p) for p in out.glob("*_IDCard.txt"))
        mod.QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: (cards, ""))
        mod.QInputDialog.getText = staticmethod(lambda *a, **k: (PLOT_NAME, True))
        ui.plotGenotypes()
        app.processEvents()
    for text in shown:
        print("module dialog: %s" % text)
    left = sorted(p.name for p in work.iterdir())
    if left:
        print("left in the working folder: %s" % ", ".join(left))
    return out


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
                Path(tempfile.mkdtemp(prefix="smoke_genotyping_%s_" % time.strftime("%Y%m%d_%H%M%S"),
                                      dir=str(REPO / "tests" / "_results"))))
        base.mkdir(parents=True, exist_ok=True)
        print("run dir   : %s" % base, flush=True)
        outs = [run_once(base / ("run%d" % i)) for i in range(1, 3 if args.twice else 2)]

    status = 0
    present = {q.name for q in outs[0].iterdir()}
    if present != EXPECTED_OUTPUTS:
        print("unexpected output files: %s" % sorted(present ^ EXPECTED_OUTPUTS))
        status = 1
    else:
        for sample, check in (("merlin", check_merlin_sample), ("merlinVar", check_variant_sample)):
            calls = read_idcard(outs[0] / (sample + "_1_IDCard.txt"))
            print("%-9s : %s" % (sample, ", ".join("%s=%s" % (g, top_call(calls.get(g, [])) or "-")
                                                  for g in MERLIN_GENOTYPES)))
            problems = check(calls)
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
