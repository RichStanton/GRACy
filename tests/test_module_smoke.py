"""Fast tests for the shared module smoke-test driver (tests/harness/module_smoke.py), #67.

The heavy part (driving a real Qt module with the bioinformatics toolchain) is run by hand; these
tests cover the pure parts every module's smoke test relies on: normalising outputs, fingerprinting
a whole output folder, recording/reading a golden manifest and comparing against it.
"""

import os
import shutil
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DRIVER = REPO / "tests" / "harness" / "module_smoke.py"


def load():
    import importlib.util
    spec = importlib.util.spec_from_file_location("module_smoke", str(DRIVER))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Normalise(unittest.TestCase):

    def setUp(self):
        self.m = load()

    def test_replaces_run_folder_paths_with_a_placeholder(self):
        text = "/tmp/run_abc/merlin.fasta\tGRACy\tmRNA\t1\t99\n"
        self.assertEqual(self.m.normalise(text, run_dirs=["/tmp/run_abc"]),
                         "<RUN>/merlin.fasta\tGRACy\tmRNA\t1\t99\n")

    def test_run_folders_may_be_paths(self):
        self.assertEqual(self.m.normalise("/tmp/r1/x\n", run_dirs=[Path("/tmp/r1"), "/tmp"]), "<RUN>/x\n")

    def test_replaces_volatile_parts_of_lines(self):
        # e.g. lofreq records its random temp folder; keep the rest of the line (its real arguments)
        text = "##source=lofreq call -q 30 -o /tmp/lofreq2_call_parallel6pujn_sa/0.vcf.gz x.bam\n"
        self.assertEqual(self.m.normalise(text, replace=[(r"lofreq2_call_parallel\w+", "lofreq2_call_parallel<TMP>")]),
                         "##source=lofreq call -q 30 -o /tmp/lofreq2_call_parallel<TMP>/0.vcf.gz x.bam\n")

    def test_drops_lines_matching_volatile_patterns(self):
        text = "Genotyping started at 14:02\nresult\t42\n"
        self.assertEqual(self.m.normalise(text, drop=[r"started at \d\d:\d\d"]), "result\t42\n")


class Fingerprints(unittest.TestCase):

    def setUp(self):
        self.m = load()
        self.root = Path(tempfile.mkdtemp(prefix="msmoke_"))
        self.addCleanup(shutil.rmtree, str(self.root))
        (self.root / "sub").mkdir()
        (self.root / "a.gff").write_text("/tmp/run_x/g.fasta\tCDS\n")
        (self.root / "sub" / "b.txt").write_text("b\n")

    def test_fingerprints_every_file_by_relative_path_after_normalising(self):
        fp1 = self.m.fingerprint_folder(self.root, run_dirs=["/tmp/run_x"])
        self.assertEqual(sorted(fp1), ["a.gff", "sub/b.txt"])
        (self.root / "a.gff").write_text("/tmp/run_y/g.fasta\tCDS\n")     # another run folder
        fp2 = self.m.fingerprint_folder(self.root, run_dirs=["/tmp/run_y"])
        self.assertEqual(fp1, fp2, "only the run folder changed, so the fingerprints must match")

    def test_manifest_round_trip_and_comparison(self):
        fp = self.m.fingerprint_folder(self.root)
        manifest = self.root.parent / (self.root.name + ".manifest")
        self.addCleanup(lambda: manifest.exists() and manifest.unlink())
        self.m.write_manifest(manifest, fp)
        self.assertEqual(self.m.read_manifest(manifest), fp)
        self.assertEqual(self.m.compare(fp, fp), [])
        changed = dict(fp, **{"a.gff": "0" * 64})
        missing = {k: v for k, v in fp.items() if k != "sub/b.txt"}
        extra = dict(fp, **{"new.txt": "1" * 64})
        problems = " ".join(self.m.compare(fp, changed) + self.m.compare(fp, missing) + self.m.compare(fp, extra))
        self.assertIn("a.gff: differs", problems)
        self.assertIn("sub/b.txt: missing", problems)
        self.assertIn("new.txt: unexpected", problems)


class Canonical(unittest.TestCase):
    """Some modules write the same content in an order that depends on the filesystem (annotation
    iterates os.listdir()); canonical forms compare content regardless of record order."""

    def setUp(self):
        self.m = load()

    def test_gff_lines_sorted(self):
        a = "g\tGRACy\tgene\t5\t9\n##comment\ng\tGRACy\tgene\t1\t4\n"
        b = "g\tGRACy\tgene\t1\t4\ng\tGRACy\tgene\t5\t9\n##comment\n"
        self.assertEqual(self.m.canonical_lines(a), self.m.canonical_lines(b))

    def test_fasta_records_sorted_by_header_with_sequences_intact(self):
        a = ">UL72\nMAAA\nCC\n>US24\nMKK\n"
        b = ">US24\nMKK\n>UL72\nMAAA\nCC\n"
        self.assertEqual(self.m.canonical_fasta(a), self.m.canonical_fasta(b))
        self.assertNotEqual(self.m.canonical_fasta(a), self.m.canonical_fasta(">UL72\nMAAA\nCG\n>US24\nMKK\n"))

    def test_paragraphs_sorted(self):
        a = "A valid ORF for UL72!\n\nUL73\nrefined\n\n"
        b = "UL73\nrefined\n\nA valid ORF for UL72!\n\n"
        self.assertEqual(self.m.canonical_paragraphs(a), self.m.canonical_paragraphs(b))

    def test_fingerprint_folder_applies_a_canonical_form_per_suffix(self):
        root = Path(tempfile.mkdtemp(prefix="msmoke_canon_"))
        self.addCleanup(shutil.rmtree, str(root))
        (root / "x.fasta").write_text(">b\nT\n>a\nA\n")
        fp1 = self.m.fingerprint_folder(root, canonical={".fasta": self.m.canonical_fasta})
        (root / "x.fasta").write_text(">a\nA\n>b\nT\n")
        fp2 = self.m.fingerprint_folder(root, canonical={".fasta": self.m.canonical_fasta})
        self.assertEqual(fp1, fp2)


class Converters(unittest.TestCase):

    def test_a_converter_turns_a_binary_file_into_text_before_fingerprinting(self):
        # e.g. a BAM: decoded with samtools, then header kept and records sorted
        m = load()
        root = Path(tempfile.mkdtemp(prefix="msmoke_conv_"))
        self.addCleanup(shutil.rmtree, str(root))
        (root / "a.bam").write_bytes(b"\x00binary-1")
        (root / "b.bam").write_bytes(b"\x00binary-2")              # different bytes, same "content"
        decode = lambda path: "@HD\nr1\nr2\n" if path.name in ("a.bam", "b.bam") else ""
        fp = m.fingerprint_folder(root, converters={".bam": decode})
        self.assertEqual(fp["a.bam"], fp["b.bam"])

    def test_fastq_canonical_sorts_whole_four_line_records(self):
        m = load()
        a = "@r2/1\nCC\n+\nII\n@r1/1\nAA\n+\nHH\n"
        b = "@r1/1\nAA\n+\nHH\n@r2/1\nCC\n+\nII\n"
        self.assertEqual(m.canonical_fastq(a), m.canonical_fastq(b))
        # a base moved to another read is a real change, not a reordering
        self.assertNotEqual(m.canonical_fastq(a), m.canonical_fastq("@r2/1\nCA\n+\nII\n@r1/1\nAC\n+\nHH\n"))

    def test_sam_canonical_keeps_header_order_and_sorts_records(self):
        m = load()
        a = "@HD\tVN:1.0\n@SQ\tSN:g\nr2\t0\tg\t5\nr1\t0\tg\t5\n"
        b = "@HD\tVN:1.0\n@SQ\tSN:g\nr1\t0\tg\t5\nr2\t0\tg\t5\n"
        self.assertEqual(m.canonical_sam(a), m.canonical_sam(b))
        self.assertTrue(m.canonical_sam(a).startswith("@HD\tVN:1.0\n@SQ"))


class Widget(unittest.TestCase):

    def test_widget_survives_garbage_collection(self):
        # The window must stay referenced: if Python collects it, Qt deletes its child widgets
        # ("wrapped C/C++ object ... has been deleted") and the module can't be driven.
        try:
            import PyQt5  # noqa: F401
        except ImportError:
            self.skipTest("PyQt5 not available (run with src/condaApp/bin/python)")
        import gc
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        m = load()
        mod = m.load_module("annotation/annotationQt.py")
        app, ui, shown = m.make_widget(mod)
        gc.collect()
        ui.selectedFilesArea.setPlainText("x.fasta")       # raises RuntimeError if deleted
        self.assertEqual(ui.selectedFilesArea.toPlainText(), "x.fasta")


class TheStartFolder(unittest.TestCase):
    """#144, shared in #152: decoys in the folder a module's window is started from must survive, and
    the batch's scratch folder must not be left in the output folder."""

    DECOYS = {"keep.bam": b"mine\n", "notes.txt": b"notes\n"}

    def setUp(self):
        self.m = load()
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(d))
        self.start, self.out = d / "start", d / "output"
        self.start.mkdir()
        self.out.mkdir()
        self.m.write_decoys(self.start, self.DECOYS)

    def check(self, absent=()):
        return self.m.check_start_folder(self.start, self.out, self.DECOYS, "genotyping", absent=absent)

    def test_the_decoys_are_written(self):
        self.assertEqual({p.name: p.read_bytes() for p in self.start.iterdir()}, self.DECOYS)

    def test_untouched_decoys_pass(self):
        self.assertEqual(self.check(), [])

    def test_deleted_moved_and_changed_decoys(self):
        (self.start / "keep.bam").rename(self.out / "keep.bam")
        (self.start / "notes.txt").write_bytes(b"changed")
        self.assertEqual(self.check(), ["keep.bam was moved into the output folder from the start folder",
                                        "notes.txt in the start folder was changed"])
        (self.out / "keep.bam").unlink()
        self.assertEqual(self.check()[0], "keep.bam was deleted from the start folder")

    def test_the_modules_scratch_folder_left_in_the_output(self):
        (self.out / ".scratch_genotyping_x1").mkdir()
        (self.out / ".scratch_readsfiltering_x2").mkdir()   # another module's: not this check's
        self.assertEqual(self.check(), ["scratch folder(s) left in the output folder: .scratch_genotyping_x1"])

    def test_files_that_must_not_be_left_in_the_start_folder(self):
        self.assertEqual(self.check(absent=["broken_1_IDCard.txt"]), [])
        (self.start / "broken_1_IDCard.txt").write_text("partial")
        self.assertEqual(self.check(absent=["broken_1_IDCard.txt"]),
                         ["broken_1_IDCard.txt was left in the start folder"])


if __name__ == "__main__":
    unittest.main()
