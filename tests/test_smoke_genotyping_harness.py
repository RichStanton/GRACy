"""Fast tests for the genotyping smoke harness's pure parts (tests/harness/smoke_genotyping.py), #66.

The heavy run (the real genotyping module, ~9 GB peak for jellyfish) is manual; these check the
IDCard reading, the sanity rules and the normalisation. Thresholds were fixed before the first real
run was looked at:
  merlin    (reads from the reference itself): Merlin's genotype is the top call in all 13 genes
  merlinVar (Merlin + ~3,900 SNPs):           Merlin's genotype is the top call in >= 11 of 13 genes
"""

import shutil
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HARNESS = REPO / "tests" / "harness" / "smoke_genotyping.py"
GENES = ["rl5a", "rl6", "rl12", "rl13", "ul1", "ul9", "ul11", "ul20", "ul73", "ul74", "ul120", "ul139", "ul146"]


def load():
    import importlib.util
    spec = importlib.util.spec_from_file_location("smoke_genotyping", str(HARNESS))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def idcard(calls):
    """calls: {gene: [(genotype, fraction, total, kmers), ...]} -> IDCard text, as the module writes it."""
    out = ""
    for gene in GENES:
        out += gene
        for g, frac, tot, k in calls.get(gene, []):
            out += "\t%s\t%s\t%d\t%d" % (g, frac, tot, k)
        out += "\n"
    return out


class MixedSample(unittest.TestCase):
    """#237: --mixed-sample genotypes merlin's reads mixed 70:30 with reads simulated (wgsim, fixed seed)
    from a clinical strain, PAV11, whose genotypes differ from Merlin's in 10 genes. Where they differ
    the gene must have both, Merlin's on top and PAV11's second at 0.10-0.45; where they agree, one;
    and the sample must carry the likely-mixed warning."""

    def setUp(self):
        self.h = load()

    def calls(self, minor=0.3, genes=None):
        calls = {}
        for gene, merlin in self.h.MERLIN_GENOTYPES.items():
            other = self.h.PAV11_GENOTYPES[gene]
            if other == merlin or (genes is not None and gene not in genes):
                calls[gene] = [(merlin, 1.0, 100, 5)]
            else:
                calls[gene] = [(other, minor, 100, 5), (merlin, 1 - minor, 100, 5)]
        return calls

    WARNING = ["likely mixed infection: 10 genes with 2+ genotypes (…)"]

    def test_pav11_differs_from_merlin_in_ten_genes(self):
        differ = [g for g, m in self.h.MERLIN_GENOTYPES.items() if self.h.PAV11_GENOTYPES[g] != m]
        self.assertEqual(len(differ), 10)

    def test_the_expected_mix_passes(self):
        self.assertEqual(self.h.check_mixed_sample(self.calls(), self.WARNING), [])

    def test_no_warning_fails(self):
        self.assertTrue(self.h.check_mixed_sample(self.calls(), []))
        self.assertTrue(self.h.check_mixed_sample(self.calls(), self.WARNING + ["low coverage (39.0-fold, below 40)"]))

    def test_a_missing_second_genotype_fails(self):
        self.assertTrue(any("ul146" in p for p in self.h.check_mixed_sample(
            self.calls(genes=set(self.h.MERLIN_GENOTYPES) - {"ul146"}), self.WARNING)))

    def test_a_share_out_of_range_fails(self):
        self.assertTrue(self.h.check_mixed_sample(self.calls(minor=0.05), self.WARNING))
        self.assertTrue(self.h.check_mixed_sample(self.calls(minor=0.5), self.WARNING))

    def test_a_second_genotype_where_they_agree_fails(self):
        calls = self.calls()
        calls["rl5a"] = [("G1", 0.8, 100, 5), ("G2", 0.2, 100, 5)]
        self.assertTrue(any("rl5a" in p for p in self.h.check_mixed_sample(calls, self.WARNING)))


class ExpectedGenotypes(unittest.TestCase):

    def test_table_matches_the_modules_classification_file(self):
        h = load()
        fasta = REPO / "src" / "scripts" / "genotyping" / "fastaFiles" / "geneClassification.fasta"
        from_file = {}
        for line in fasta.read_text().splitlines():
            if line.startswith(">") and "_Merlin_" in line:
                gene, _, genotype = line[1:].split("_")
                from_file[gene] = genotype
        self.assertEqual(set(load().MERLIN_GENOTYPES), set(GENES))
        for gene, genotype in h.MERLIN_GENOTYPES.items():
            self.assertEqual(genotype, from_file[gene], gene)


class ReadIdcard(unittest.TestCase):

    def test_parses_calls_and_genes_without_calls(self):
        h = load()
        d = Path(tempfile.mkdtemp(prefix="geno_id_"))
        self.addCleanup(shutil.rmtree, str(d))
        (d / "s_1_IDCard.txt").write_text(idcard({"rl5a": [("G1", 0.9, 100, 40), ("G5", 0.1, 100, 3)]}))
        calls = h.read_idcard(d / "s_1_IDCard.txt")
        self.assertEqual(set(calls), set(GENES))
        self.assertEqual(calls["rl5a"], [("G1", 0.9, 100, 40), ("G5", 0.1, 100, 3)])
        self.assertEqual(calls["ul146"], [])

    def test_top_call_is_the_largest_fraction_or_none(self):
        h = load()
        self.assertEqual(h.top_call([("G5", 0.1, 100, 3), ("G1", 0.9, 100, 40)]), "G1")
        self.assertIsNone(h.top_call([]))


class Sanity(unittest.TestCase):

    def setUp(self):
        self.h = load()
        self.merlin = {g: [(t, 1.0, 50, 20)] for g, t in self.h.MERLIN_GENOTYPES.items()}

    def test_merlin_sample_needs_merlin_on_top_in_every_gene(self):
        self.assertEqual(self.h.check_merlin_sample(self.merlin), [])
        wrong = dict(self.merlin, ul146=[("G1", 0.6, 50, 9), ("G2", 0.4, 50, 9)])
        self.assertTrue(any("ul146" in p for p in self.h.check_merlin_sample(wrong)))
        missing = dict(self.merlin, rl13=[])
        self.assertTrue(any("rl13" in p for p in self.h.check_merlin_sample(missing)))

    def test_variant_sample_allows_two_genes_off(self):
        two_off = dict(self.merlin, rl13=[], ul146=[("G1", 1.0, 50, 9)])
        self.assertEqual(self.h.check_variant_sample(two_off), [])
        three_off = dict(two_off, ul1=[("G1", 1.0, 50, 9)])
        self.assertTrue(self.h.check_variant_sample(three_off))


class FailingSample(unittest.TestCase):
    """#47: --with-failing-sample adds a sample with a quality line shorter than its read, to show
    per-sample failover. Since #86 the input check rejects it (before, bowtie2 did)."""

    def setUp(self):
        self.h = load()
        self.d = Path(tempfile.mkdtemp(prefix="geno_fail_"))
        self.addCleanup(shutil.rmtree, str(self.d))

    def test_broken_sample_has_exactly_one_short_quality_line_per_mate(self):
        pair = self.h.write_broken_sample(self.d)
        self.assertEqual([p.name for p in pair], ["broken_1.fastq", "broken_2.fastq"])
        for p in pair:
            lines = p.read_text().splitlines()
            self.assertEqual(len(lines) % 4, 0)
            short = [i for i in range(0, len(lines), 4) if len(lines[i + 3]) != len(lines[i + 1])]
            self.assertEqual(len(short), 1)
            self.assertLess(len(lines[short[0] + 3]), len(lines[short[0] + 1]))
        self.assertEqual(pair[0].read_bytes(), self.h.write_broken_sample(self.d)[0].read_bytes())

    def write_outputs(self, ok, failed):
        for s in ok:
            (self.d / (s + "_1_IDCard.txt")).write_text("rl5a\n")
        for s in failed:
            (self.d / (s + "_1_FAILED")).write_text(
                "GRACy: this sample FAILED (now)\nstage: input check\nerror: FastqError: broken_1.fastq: "
                "record 501 has a quality line of length 140 but a sequence of length 150\n")
        (self.d / "batch_summary.txt").write_text(
            "%d of %d samples completed.\n" % (len(ok), len(ok) + len(failed)))

    def test_batch_outcome_passes_when_only_the_broken_sample_failed_as_expected(self):
        self.write_outputs(["merlin", "merlinVar"], ["broken"])
        self.assertEqual(self.h.check_batch(self.d, ["merlin", "merlinVar"], ["broken"]), [])

    def test_batch_outcome_problems(self):
        self.write_outputs(["merlin", "merlinVar"], [])
        self.assertTrue(self.h.check_batch(self.d, ["merlin", "merlinVar"], ["broken"]))   # no marker, 2 of 2
        self.write_outputs(["merlin"], ["merlinVar"])
        self.assertTrue(self.h.check_batch(self.d, ["merlin", "merlinVar"], []))           # a good sample failed
        (self.d / "broken_1_IDCard.txt").write_text("rl5a\n")
        self.write_outputs(["merlin", "merlinVar"], ["broken"])
        self.assertTrue(any("IDCard" in p for p in
                            self.h.check_batch(self.d, ["merlin", "merlinVar"], ["broken"])))  # failed but has a result

    def test_the_input_check_must_catch_the_broken_sample(self):
        """#86: before, bowtie2 rejected it in stage "reference coverage"."""
        self.write_outputs(["merlin", "merlinVar"], ["broken"])
        (self.d / "broken_1_FAILED").write_text(
            "GRACy: this sample FAILED (now)\nstage: reference coverage\ntool: bowtie2\nexit code: 134\n")
        self.assertTrue(any("input check" in p for p in
                            self.h.check_batch(self.d, ["merlin", "merlinVar"], ["broken"])))


class Fingerprint(unittest.TestCase):

    def log(self, hhmm, reads):
        return ("Genotyping sample merlin  started at %s\n"
                "rl5a\tFor genotype G1 there are %d reads matching\n"
                "Genotyping sample merlin_1  ended at %s\n" % (hhmm, reads, hhmm))

    def test_log_times_are_ignored_but_counts_are_not(self):
        h = load()
        a = Path(tempfile.mkdtemp(prefix="genofp_a_"))
        b = Path(tempfile.mkdtemp(prefix="genofp_b_"))
        self.addCleanup(shutil.rmtree, str(a))
        self.addCleanup(shutil.rmtree, str(b))
        (a / "merlin_1_logFile.txt").write_text(self.log("09:15", 120))
        (b / "merlin_1_logFile.txt").write_text(self.log("23:59", 120))
        self.assertEqual(h.fingerprints(a), h.fingerprints(b))
        (b / "merlin_1_logFile.txt").write_text(self.log("23:59", 121))
        self.assertNotEqual(h.fingerprints(a), h.fingerprints(b))

    def test_command_runner_lines_and_files_are_not_fingerprinted(self):
        """#47: the runner adds "\\nHH:MM:SS OK tool (s)" lines to the log, a tools.log per sample
        and batch_summary.txt; the module's own output must still match the pre-migration golden."""
        h = load()
        a = Path(tempfile.mkdtemp(prefix="genofp_a_"))
        b = Path(tempfile.mkdtemp(prefix="genofp_b_"))
        self.addCleanup(shutil.rmtree, str(a))
        self.addCleanup(shutil.rmtree, str(b))
        (a / "merlin_1_logFile.txt").write_text(self.log("09:15", 120))
        lines = self.log("09:15", 120).splitlines(True)
        runner = "\n14:02:11 OK fastuniq (0.4 s)\n\n14:02:13 OK jellyfish (51.2 s)\n"
        (b / "merlin_1_logFile.txt").write_text(lines[0] + runner + "".join(lines[1:]) + runner)
        (b / "merlin_1_tools.log").write_text("=== 14:02:11 fastuniq exit 0 (0.4 s)\n")
        (b / "batch_summary.txt").write_text("1 of 1 samples completed.\n")
        self.assertEqual(h.fingerprints(a), h.fingerprints(b))
        (b / "merlin_1_logFile.txt").write_text(lines[0] + runner + "".join(lines[1:]).replace("120", "121"))
        self.assertNotEqual(h.fingerprints(a), h.fingerprints(b))


DRIVE_HEADLESS = r"""
import json, sys
sys.path.insert(0, %(utils)r)
import importlib.util
from pathlib import Path
spec = importlib.util.spec_from_file_location("smoke_genotyping", %(harness)r)
h = importlib.util.module_from_spec(spec); spec.loader.exec_module(h)
import genotypingpipeline, genotypeplot
seen = {}
def fake(pairs, settings, log=print, on_sample=None):
    seen["pairs"] = [[Path(a).name, Path(b).name] for a, b in pairs]
    seen["settings"] = {k: getattr(settings, k) for k in settings.__dataclass_fields__}
    for a, _ in pairs:   # what a completed sample leaves in the batch folder
        Path(settings.batch_dir, Path(a).name.replace(".fastq", "_IDCard.txt")).write_text("x")
    return []
genotypingpipeline.genotype_batch = fake
genotypeplot.plot_genotypes = lambda cards, png: seen.setdefault("plot", [[Path(c).name for c in cards], png])
h.write_broken_sample = lambda folder: (Path(folder).mkdir(parents=True, exist_ok=True), [Path(folder) / "broken_1.fastq", Path(folder) / "broken_2.fastq"])[1]
seen["out"] = str(h.run_once(Path(%(run_dir)r), failing=%(failing)r))
seen["qt"] = sorted(m for m in sys.modules if m.startswith("PyQt"))
print(json.dumps(seen))
"""


class DrivesThePipelineHeadless(unittest.TestCase):
    """#134: the harness calls genotype_batch and plot_genotypes itself, with no window and no Qt."""

    def drive(self, failing):
        import json, subprocess, sys
        run_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, run_dir)
        code = DRIVE_HEADLESS % {"utils": str(REPO / "src" / "scripts" / "utils"), "harness": str(HARNESS),
                                 "run_dir": run_dir, "failing": failing}
        out = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return run_dir, json.loads(out.stdout.strip().splitlines()[-1])

    def test_the_module_defaults_and_the_plot(self):
        run_dir, seen = self.drive(failing=False)
        self.assertEqual(seen["pairs"], [["merlin_1.fastq", "merlin_2.fastq"], ["merlinVar_1.fastq", "merlinVar_2.fastq"]])
        self.assertEqual(seen["settings"], {
            "batch_dir": run_dir + "/output",
            "db_file": str(REPO) + "/src/scripts/genotyping/kmerDB/mainDB_seqs_filtered.txt",
            "min_reads": 10, "min_share": 0.01, "threads": 8, "installation_directory": str(REPO) + "/",
            "scratch_dir": run_dir + "/work", "mixed_min_genes": 2, "mixed_min_share": 0.10,   # #237's defaults
            "min_kmer_coverage": 0.01, "min_kmers": 2, "low_coverage": 40, "no_call_min_genes": 3,   # #254's
            "unsupported_ratio": 5.0, "unsupported_coverage": 0.10,   # #406's
            "weak_survivor_coverage": 0.50, "min_breadth": 0.85})   # #409's
        self.assertEqual(seen["plot"], [["merlinVar_1_IDCard.txt", "merlin_1_IDCard.txt"],
                                        run_dir + "/output/genotypes.png"])
        self.assertEqual(seen["qt"], [])

    def test_the_failing_sample_is_in_the_batch(self):
        _, seen = self.drive(failing=True)
        self.assertEqual(seen["pairs"][0], ["broken_1.fastq", "broken_2.fastq"])
        self.assertEqual(len(seen["pairs"]), 3)


class ThroughTheWindow(unittest.TestCase):
    """#139 --via-window: the batch runs through the real window, offscreen, on its worker thread."""

    def setUp(self):
        self.h = load()

    def window(self, **over):
        seen = {"dialog": ["Warning", "Genotyping finished", "2 of 3 samples completed.\n..."],
                "ticks": 900, "max_gap": 0.2}
        seen.update(over)
        return seen

    def test_a_good_run_passes(self):
        self.assertEqual(self.h.check_window(self.window()), [])

    def test_no_dialog(self):
        self.assertIn("no end-of-batch dialog", self.h.check_window(self.window(dialog=None))[0])

    def test_the_wrong_dialog(self):
        for dialog in (["Information", "Genotyping finished", "2 of 3 samples completed."],
                       ["Critical", "Genotyping stopped", "Genotyping stopped unexpectedly."],
                       ["Warning", "Genotyping finished", "1 of 3 samples completed."]):
            with self.subTest(dialog=dialog):
                self.assertTrue(self.h.check_window(self.window(dialog=dialog)))

    def test_a_frozen_window(self):
        problems = self.h.check_window(self.window(max_gap=7.5))
        self.assertEqual(len(problems), 1)
        self.assertIn("7.5 s", problems[0])

    def test_it_needs_the_failing_sample(self):
        import contextlib, io
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit):
            self.h.main(["--via-window"])
        self.assertIn("--with-failing-sample", err.getvalue())

    def test_the_window_gets_the_smoke_settings_and_reports_its_dialog(self):
        import importlib.util, json, os, subprocess, sys
        self.h = load()
        if not importlib.util.find_spec("PyQt5"):
            self.skipTest("needs PyQt5 (the app env, src/condaApp)")
        run_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, run_dir)
        code = (DRIVE_HEADLESS
                .replace("import json, sys", "import json, os, sys\nhere = os.getcwd()")
                .replace("seen = {}", "seen = {}; window = {}")
                .replace("failing=%(failing)r)", "failing=%(failing)r, window=window)")
                .replace("print(json.dumps(seen))",
                         "seen['window'] = window; seen['cwd_kept'] = os.getcwd() == here; print(json.dumps(seen))"))
        code = code % {"utils": str(REPO / "src" / "scripts" / "utils"), "harness": str(HARNESS),
                       "run_dir": run_dir, "failing": True}
        out = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             universal_newlines=True, env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
        self.assertEqual(out.returncode, 0, out.stderr)
        seen = json.loads(out.stdout.strip().splitlines()[-1])
        # The same settings as the headless run, typed into the window's fields. Its scratch folder is
        # its own, inside the output folder, not the work folder Genotype! is pressed from (#152).
        scratch = seen["settings"].pop("scratch_dir")
        self.assertTrue(scratch.startswith(run_dir + "/output/.scratch_genotyping_"), scratch)
        self.assertEqual(seen["settings"], {
            "batch_dir": run_dir + "/output",
            "db_file": str(REPO) + "/src/scripts/genotyping/kmerDB/mainDB_seqs_filtered.txt",
            "min_reads": 10, "min_share": 0.01, "threads": 8, "installation_directory": str(REPO) + "/",
            "mixed_min_genes": 2, "mixed_min_share": 0.10,   # #237's defaults: not in the window
            "min_kmer_coverage": 0.01, "min_kmers": 2, "low_coverage": 40, "no_call_min_genes": 3,   # #254's: not in the window either
            "unsupported_ratio": 5.0, "unsupported_coverage": 0.10,   # #406's: not in the window either
            "weak_survivor_coverage": 0.50, "min_breadth": 0.85})   # #409's: not in the window either
        self.assertEqual(seen["pairs"][0], ["broken_1.fastq", "broken_2.fastq"])
        self.assertEqual(len(seen["pairs"]), 3)
        self.assertEqual(seen["plot"][1], run_dir + "/output/genotypes.png")   # the harness still plots
        self.assertEqual(seen["window"]["dialog"][:2], ["Information", "Genotyping finished"])
        self.assertIn("PyQt5", " ".join(seen["qt"]))
        self.assertTrue(seen["cwd_kept"])
        # #152: Genotype! is pressed from a folder of decoys, checked afterwards (the fake batch
        # touches nothing, so they pass).
        self.assertEqual(sorted(os.listdir(run_dir + "/work")), sorted(self.h.DECOYS))
        self.assertEqual(seen["window"]["start_folder"], [])


class TheStartFolderIsLeftAlone(unittest.TestCase):
    """#152: a --via-window run starts from a folder holding decoys of the kinds genotyping used to
    delete there (`*.jf`, `counts.txt`, `null`, `alignmenthsbfy43223.*`) and a <sample> file; every
    one must survive, and the failed sample's partial ID card must not be left there."""

    def setUp(self):
        self.h = load()
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(d))
        self.start, self.out = d / "start", d / "output"
        self.start.mkdir()
        self.out.mkdir()
        self.h.write_decoys(self.start)

    def test_the_decoys(self):
        self.assertEqual(sorted(self.h.DECOYS), ["alignmenthsbfy43223.bam", "counts.txt", "merlin_notes.txt",
                                                 "mine.jf", "null"])
        self.assertEqual(self.h.check_start_folder(self.start, self.out), [])

    def test_what_genotyping_did_in_the_start_folder_fails(self):
        for name in ("mine.jf", "counts.txt", "null"):
            (self.start / name).unlink()
        (self.start / "broken_1_IDCard.txt").write_text("partial")
        (self.out / ".scratch_genotyping_x").mkdir()
        self.assertEqual(self.h.check_start_folder(self.start, self.out), [
            "counts.txt was deleted from the start folder", "mine.jf was deleted from the start folder",
            "null was deleted from the start folder", "broken_1_IDCard.txt was left in the start folder",
            "scratch folder(s) left in the output folder: .scratch_genotyping_x"])

    def test_it_is_reported_apart_from_the_window_check(self):
        # The tick limit fails until #175; the start folder is reported on its own line.
        seen = {"dialog": ["Warning", "Genotyping finished", "2 of 3 samples completed."], "ticks": 900,
                "max_gap": 0.2, "start_folder": ["mine.jf was deleted from the start folder"]}
        self.assertEqual(self.h.check_window(seen), [])


if __name__ == "__main__":
    unittest.main()
