"""Shared driver for module smoke tests (#66-#70): run a GRACy Qt module headless, fingerprint
every output file, and compare against a golden manifest. First used by the annotation smoke test
(#67); smoke_assembly.py (#11) predates it and keeps its own single-genome fingerprint.

Pure parts (normalise, fingerprint_folder, manifests, compare) need no PyQt or toolchain and are
unit-tested in tests/test_module_smoke.py. load_module / make_widget need the bundled interpreter.
"""

import hashlib
import importlib.util
import os
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RUN_PLACEHOLDER = "<RUN>"


# --- Pure parts ------------------------------------------------------------------------------
def normalise(text, run_dirs=(), drop=(), replace=()):
    """Make output text comparable across runs: replace run-folder paths with <RUN>, apply regex
    `replace` pairs (pattern, replacement) for volatile parts of lines (e.g. random temp names),
    and drop lines matching any regex in `drop` (e.g. timestamps)."""
    for d in sorted(run_dirs, key=lambda d: len(str(d)), reverse=True):   # longest first: nested folders
        text = text.replace(str(d).rstrip("/"), RUN_PLACEHOLDER)
    for pattern, repl in replace:
        text = re.sub(pattern, repl, text)
    if drop:
        pattern = re.compile("|".join("(?:%s)" % p for p in drop))
        text = "".join(line for line in text.splitlines(True) if not pattern.search(line))
    return text


# Canonical forms: some modules write the same records in an order that depends on the filesystem
# (e.g. annotation iterates os.listdir()), so compare content regardless of record order.
def canonical_lines(text):
    """Lines sorted (e.g. GFF features)."""
    return "".join(sorted(line + "\n" for line in text.splitlines()))


def canonical_fasta(text):
    """FASTA records sorted by header; each record's sequence kept exactly."""
    records = [">" + r for r in text.split(">")[1:]]
    records = [r if r.endswith("\n") else r + "\n" for r in records]
    return "".join(sorted(records))


def canonical_paragraphs(text):
    """Blank-line-separated blocks sorted (e.g. per-gene warning messages)."""
    blocks = [b.strip("\n") for b in text.split("\n\n") if b.strip()]
    return "".join(b + "\n\n" for b in sorted(blocks))


def canonical_fastq(text):
    """FASTQ records (4 lines each) sorted: the same reads in any order compare equal. Multi-threaded
    aligners and anything fed by them (e.g. reads left after host removal) can reorder reads."""
    lines = text.splitlines()
    records = ["\n".join(lines[i:i + 4]) + "\n" for i in range(0, len(lines), 4)]
    return "".join(sorted(records))


def canonical_sam(text):
    """SAM text (e.g. a decoded BAM): header lines in order, alignment records sorted. Records that
    tie on position can come out in any order from a multi-threaded aligner."""
    lines = text.splitlines()
    header = [l for l in lines if l.startswith("@")]
    records = sorted(l for l in lines if not l.startswith("@"))
    return "".join(l + "\n" for l in header + records)


def fingerprint_folder(root, run_dirs=(), drop=(), binary_suffixes=(".png", ".pdf", ".bam", ".gz"),
                       canonical=None, replace=(), converters=None):
    """{relative path: sha256} for every file under root. A file whose suffix has a converter
    ({".bam": path -> text}) is converted to text first; text is normalised, then put in the
    canonical form registered for its suffix in `canonical` ({".gff": canonical_lines, ...})."""
    root = Path(root)
    canonical = canonical or {}
    converters = converters or {}
    out = {}
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        data = path.read_bytes()
        converter = next((c for s, c in converters.items() if rel.endswith(s)), None)
        if converter is not None or not rel.endswith(tuple(binary_suffixes)):
            raw = converter(path) if converter is not None else data.decode("utf-8", "replace")
            text = normalise(raw, run_dirs, drop, replace)
            for suffix, form in canonical.items():
                if rel.endswith(suffix):
                    text = form(text)
                    break
            data = text.encode("utf-8")
        out[rel] = hashlib.sha256(data).hexdigest()
    return out


def write_manifest(path, fingerprints):
    Path(path).write_text("".join("%s  %s\n" % (fingerprints[k], k) for k in sorted(fingerprints)))


def read_manifest(path):
    out = {}
    for line in Path(path).read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            digest, rel = line.split("  ", 1)
            out[rel] = digest
    return out


def compare(golden, actual):
    """Problems as text lines; [] means identical."""
    problems = []
    for rel in sorted(set(golden) | set(actual)):
        if rel not in actual:
            problems.append("%s: missing (expected by the golden)" % rel)
        elif rel not in golden:
            problems.append("%s: unexpected (not in the golden)" % rel)
        elif golden[rel] != actual[rel]:
            problems.append("%s: differs" % rel)
    return problems


# --- Driving a real module (needs the bundled interpreter, PyQt5) ------------------------------
def load_module(relpath):
    """Import src/scripts/<relpath> and set its `installationDirectory` global, as GRACy.py does
    when it launches a module (`python module.py <installDir>`)."""
    path = REPO / "src" / "scripts" / relpath
    spec = importlib.util.spec_from_file_location(path.stem, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.installationDirectory = str(REPO) + "/"
    return mod


def make_widget(mod):
    """setupUi on an offscreen widget; dialogs can't block a headless run. Returns (app, ui, shown)
    where `shown` collects the text of any message box the module tries to show."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    shown = []

    def _accept(box):
        shown.append(box.text())
        return 0

    mod.QMessageBox.exec_ = _accept
    app = mod.QtWidgets.QApplication.instance() or mod.QtWidgets.QApplication([])
    form = mod.QtWidgets.QWidget()
    ui = mod.Ui_Form()
    ui.setupUi(form, str(REPO) + "/")
    # Keep the window referenced from ui: if Python collects it, Qt deletes all its child widgets.
    ui._smoke_form = form
    return app, ui, shown


class chdir:
    """Run the module from a given folder (modules write their outputs into the current folder)."""

    def __init__(self, path):
        self.path, self.prev = str(path), None

    def __enter__(self):
        self.prev = os.getcwd()
        os.chdir(self.path)

    def __exit__(self, *exc):
        os.chdir(self.prev)


# --- The folder a window is started from (#144; shared in #152) --------------------------------
# A module's --via-window run starts from a folder of decoys: files of the kinds its pipeline used to
# delete or move when it worked in the folder GRACy was started from. Every one must survive.
def write_decoys(folder, decoys):
    """Write `decoys` ({name: bytes}) into `folder`."""
    for name, data in decoys.items():
        (Path(folder) / name).write_bytes(data)


def check_start_folder(start, out, decoys, module, absent=()):
    """Problems if a decoy in `start` was deleted, moved into `out` or changed; if a name in `absent`
    (e.g. a failed sample's partial ID card) was left in `start`; or if `module`'s scratch folder
    (`.scratch_<module>_*`) was left in `out`."""
    start, out = Path(start), Path(out)
    problems = []
    for name, data in sorted(decoys.items()):
        here = start / name
        if (out / name).exists() and not here.exists():
            problems.append("%s was moved into the output folder from the start folder" % name)
        elif not here.exists():
            problems.append("%s was deleted from the start folder" % name)
        elif here.read_bytes() != data:
            problems.append("%s in the start folder was changed" % name)
    for name in absent:
        if (start / name).exists():
            problems.append("%s was left in the start folder" % name)
    left = sorted(p.name for p in out.glob(".scratch_%s_*" % module))
    if left:
        problems.append("scratch folder(s) left in the output folder: %s" % ", ".join(left))
    return problems
