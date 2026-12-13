"""The coverage-gap smoke test (#58): its fixture generator and the harness's pure checks.

Stage 5 (refine assembly) closes gaps, but neither testDataset read set leaves one, so its
gap-closing path never ran in a smoke test. `smoke_assembly.sh --coverage-gap` assembles reads
with two deliberate gaps: window A (Merlin 60,001-61,000) removed from the assembly reads only,
so it should be closed; window B (120,001-121,000) removed from the fill reads too, so it must be
left open. These tests cover everything that doesn't need the toolchain:

- the generator's choice of pairs (tests/harness/make_coverage_gap_fixture.py), on SAM lines;
- the committed name lists;
- filtering the FASTQs by name, the conf, and the mode's exclusivity;
- the five checks, on synthetic run folders.
"""
import importlib.util
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HARNESS = REPO / "tests" / "harness"
FIXTURES = REPO / "tests" / "fixtures" / "coverage_gap"
sys.path.insert(0, str(REPO / "src" / "scripts" / "utils"))

import pathcheck  # noqa: E402


def _load(name):
    spec = importlib.util.spec_from_file_location(name, str(HARNESS / (name + ".py")))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gen = _load("make_coverage_gap_fixture")
h = _load("smoke_assembly")


def sam(name, flag, pos, cigar="150M", ref="merlin"):
    return "\t".join([name, str(flag), ref, str(pos), "42", cigar, "=", "0", "0", "*", "*"])


class Generator(unittest.TestCase):
    W = (1001, 2000)

    def test_cigar_reference_length(self):
        self.assertEqual(gen.ref_length("150M"), 150)
        self.assertEqual(gen.ref_length("10S100M5I20M3D12M"), 135)   # S and I don't use the reference

    def test_a_fragment_spanning_the_window_is_removed_though_neither_mate_touches_it(self):
        lines = [sam("p", 99, 700), sam("p", 147, 2100)]        # 700-849 ... 2100-2249
        self.assertEqual(gen.pairs_to_remove(lines, [self.W]), ["p"])

    def test_fragments_outside_or_touching_only_the_edge(self):
        lines = [sam("left", 99, 700), sam("left", 147, 850),        # ends at 999
                 sam("touch", 99, 850), sam("touch", 147, 851),      # ends at 1000, just before
                 sam("edge", 99, 850), sam("edge", 147, 852),        # ends at 1001, the window's first base
                 sam("right", 99, 2001), sam("right", 147, 2100)]
        self.assertEqual(gen.pairs_to_remove(lines, [self.W]), ["edge"])

    def test_far_apart_mates_count_only_their_own_spans(self):
        lines = [sam("far", 65, 100), sam("far", 129, 5000),         # a "fragment" would span the window
                 sam("one", 65, 1500), sam("one", 129, 9000)]
        self.assertEqual(gen.pairs_to_remove(lines, [self.W]), ["one"])

    def test_unmapped_pairs_are_kept_and_one_mapped_mate_decides(self):
        lines = [sam("none", 77, 0, "*", "*"), sam("none", 141, 0, "*", "*"),
                 sam("half", 73, 1200), sam("half", 133, 0, "*", "*"),
                 "@SQ\tSN:merlin\tLN:5000",
                 sam("sec", 99 | 0x100, 1200)]                        # a secondary hit alone doesn't count
        self.assertEqual(gen.pairs_to_remove(lines, [self.W]), ["half"])

    def test_windows_and_read_sets_are_the_decided_ones(self):
        self.assertEqual(gen.WINDOW_A, (60001, 61000))
        self.assertEqual(gen.WINDOW_B, (120001, 121000))
        self.assertEqual(gen.REMOVALS["merlin"][1], (gen.WINDOW_A, gen.WINDOW_B))
        self.assertEqual(gen.REMOVALS["merlinVar"][1], (gen.WINDOW_B,))


class CommittedLists(unittest.TestCase):

    def names(self, label):
        return (FIXTURES / (label + "_remove.txt")).read_text().splitlines()

    def test_lists_are_sorted_unique_and_plausibly_sized(self):
        # ~127x coverage of 150 bp pairs: a 1 kb window loses roughly 600 pairs
        for label, windows, prefix in (("merlin", 2, "merlinGenome-"), ("merlinVar", 1, "merlinGenome4000NSNPs-")):
            with self.subTest(label=label):
                names = self.names(label)
                self.assertEqual(names, sorted(set(names)))
                self.assertTrue(400 * windows <= len(names) <= 900 * windows, len(names))
                self.assertTrue(all(n.startswith(prefix) and "/" not in n for n in names))

    def test_assembly_reads_lose_two_windows_and_fill_reads_one(self):
        ratio = len(self.names("merlin")) / len(self.names("merlinVar"))
        self.assertTrue(1.6 <= ratio <= 2.4, ratio)


class FilteringAndConf(unittest.TestCase):

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="gap_conf_"))
        self.addCleanup(shutil.rmtree, str(self.dir))

    def test_pair_name_from_a_fastq_header(self):
        self.assertEqual(h.fastq_pair_name("@merlinGenome-2707790/1\n"), "merlinGenome-2707790")
        self.assertEqual(h.fastq_pair_name("@r7/2 extra words\n"), "r7")
        self.assertEqual(h.fastq_pair_name("@r7 1:N:0\n"), "r7")

    def test_filter_drops_named_records_whole(self):
        src = self.dir / "in.fastq"
        src.write_text("@a/1\nACGT\n+\nIIII\n@b/1\nGGGG\n+\n@@@@\n@c/1\nTTTT\n+\nIIII\n")
        dst = self.dir / "out.fastq"
        kept, dropped = h.filter_fastq(src, dst, {"b"})
        self.assertEqual((kept, dropped), (2, 1))
        self.assertEqual(dst.read_text(), "@a/1\nACGT\n+\nIIII\n@c/1\nTTTT\n+\nIIII\n")

    def test_gap_conf_uses_filtered_reads_for_both_sets(self):
        reads = self.dir / "reads"
        reads.mkdir()
        for stem in ("merlin", "merlinVar"):
            for mate in ("1", "2"):
                (reads / ("%s_%s.fastq" % (stem, mate))).write_text(
                    "@keep/%s\nACGT\n+\nIIII\n@%sGenome-1/%s\nACGT\n+\nIIII\n" % (mate, stem, mate))
        lists = self.dir / "lists"
        lists.mkdir()
        (lists / "merlin_remove.txt").write_text("merlinGenome-1\n")
        (lists / "merlinVar_remove.txt").write_text("merlinVarGenome-1\n")
        conf = h.render_gap_conf(self.dir, reads_dir=reads, lists_dir=lists, report=lambda line: None)
        text = conf.read_text()
        gap_reads = self.dir / h.GAP_READS_FOLDER
        for line in ("Project_name\tmerlin\n",
                     "Read1_toAssemble\t%s/merlin_1.fastq\n" % gap_reads,
                     "Read2_toAssemble\t%s/merlin_2.fastq\n" % gap_reads,
                     "Read1_toFill\t%s/merlinVar_1.fastq\n" % gap_reads,
                     "Read2_toFill\t%s/merlinVar_2.fastq\n" % gap_reads):
            self.assertIn(line, text)
        for stem in ("merlin", "merlinVar"):
            for mate in ("1", "2"):
                self.assertEqual((gap_reads / ("%s_%s.fastq" % (stem, mate))).read_text(),
                                 "@keep/%s\nACGT\n+\nIIII\n" % mate)

    def test_the_reads_folder_is_one_the_tools_cant_handle(self):
        # #284: the gap runs show that reads can be in a folder called anything.
        self.assertIn('contains a space, "(", "&"', pathcheck.folder_problem("/" + h.GAP_READS_FOLDER, pathcheck.ASSEMBLY))

    def test_mode_is_exclusive(self):
        for other in ("--variant-reads", "--with-failing-genome"):
            with self.subTest(other=other), self.assertRaises(SystemExit) as cm:
                import contextlib
                import io
                with contextlib.redirect_stderr(io.StringIO()):
                    h.main(["--coverage-gap", other])
            self.assertEqual(cm.exception.code, 2)


# --- the five checks, on a synthetic Merlin-like genome and run folder ---------------------
def random_seq(n, seed):
    import random
    rng = random.Random(seed)
    return "".join(rng.choice("ACGT") for _ in range(n))


class Checks(unittest.TestCase):
    """A 30 kb "reference" with windows A (10,001-11,000) and B (20,001-21,000)."""

    A, B = (10001, 11000), (20001, 21000)

    def setUp(self):
        self.ref = random_seq(30000, 58)
        self.run = Path(tempfile.mkdtemp(prefix="gap_checks_"))
        self.addCleanup(shutil.rmtree, str(self.run))
        self.sample = self.run / "merlin"
        self.refine = self.sample / "5_refineAssembly"
        self.refine.mkdir(parents=True)
        # #99: a gap left open is listed in notRefined.txt, and in logFile.log, where it is in the genome
        # delivered (#296): 300 bases further on than in stage 5's
        not_closed = "19690-20705 (joinScaffolds_careful.py and joinScaffolds.py both failed)\n"
        self.log_gaps("19990-21015 (joinScaffolds_careful.py and joinScaffolds.py both failed)\n")
        (self.refine / "notRefined.txt").write_text(not_closed)
        # stage-5 input: Merlin with 300 bp missing at the start, so its coordinates are offset
        self.stage4 = self.ref[300:]
        self.genome = self.ref                                      # A closed, B as it was
        self.attempts = [("joinScaffolds_careful.py", 9721, 10690), ("joinScaffolds.py", 9721, 10690),
                         ("joinScaffolds_careful.py", 19690, 20705), ("joinScaffolds.py", 19690, 20705)]
        self.joined = [(9721, 10690)]

    def log_gaps(self, *lines):
        (self.sample / "logFile.log").write_text(
            "Assembly sequence refining ended at 12:00\nWARNING! %d gaps left open. Positions in merlin_genome.fasta:\n"
            % len(lines) + "".join(lines) + "\nSecond consensus calling ended at 12:30\n")

    def lay_out(self):
        (self.sample / "4_createConsensus").mkdir(exist_ok=True)
        (self.sample / "4_createConsensus" / "merlin_genome.fasta").write_text(">s4\n%s\n" % self.stage4)
        log = []
        for joiner, s, e in self.attempts:
            log.append("=== 12:00:00 python3 exit 0 (1.0 s)\n$ /x/src/condaApp/bin/python %s join r1 r2 "
                       "finalScaffold_%d_%d_f.txt f finalScaffold_%d_%d_f.txt f /x/ 4\n--- stderr\nnoise\n"
                       % (joiner, s - 1500, s - 500, e + 500, e + 1500))
        (self.sample / "tools.log").write_text("".join(log))
        for s, e in self.joined:
            (self.refine / ("joined_finalScaffold_%d_%d_f.txt_finalScaffold_%d_%d_f.txt"
                            % (s - 1500, s - 500, e + 500, e + 1500))).write_text(">j\nACGT\n")
        return h.check_coverage_gap(self.run, self.genome, self.ref, windows={"A": self.A, "B": self.B},
                                    min_len=1000)

    def test_attempts_are_parsed_from_the_joiner_commands(self):
        self.lay_out()
        self.assertEqual(h.parse_join_attempts((self.sample / "tools.log").read_text()), self.attempts)

    def test_expected_outcome_passes_with_reports(self):
        problems, notes = self.lay_out()
        self.assertEqual(problems, [])
        text = "\n".join(notes)
        self.assertIn("A closed by joinScaffolds.py", text)
        self.assertIn("B left open", text)
        self.assertIn("B reported as not closed", text)

    def test_window_coordinates_follow_the_stage4_genome(self):
        # attempts at Merlin coordinates, 2.3 kb from the stage-4 ones (offset 300 + 2,000): no match
        self.attempts = [(j, s + 2300, e + 2300) for j, s, e in self.attempts]
        self.joined = [(s + 2300, e + 2300) for s, e in self.joined]
        problems, _ = self.lay_out()
        self.assertTrue(any("joinScaffolds_careful.py never ran for a gap at window A" in p for p in problems), problems)
        self.assertTrue(any("window B" in p for p in problems), problems)

    def test_failed_marker_or_implausible_genome_fails_check_1(self):
        (self.sample / "FAILED").write_text("stage: 5\n")
        self.genome = "N" * len(self.ref)
        problems, _ = self.lay_out()
        self.assertTrue(any("FAILED" in p for p in problems), problems)
        self.assertTrue(any("too many Ns" in p for p in problems), problems)

    def test_a_not_closed_fails_check_3(self):
        self.joined = []
        self.genome = self.ref[:10000] + "N" * 1000 + self.ref[11000:]
        problems, _ = self.lay_out()
        self.assertTrue(any("A" in p and "joined_" in p for p in problems), problems)
        self.assertTrue(any("A" in p and "N" in p for p in problems), problems)

    def test_a_closed_with_the_wrong_length_fails_check_3(self):
        self.genome = self.ref[:10000] + self.ref[10000:10800] + self.ref[11000:]   # 800 bp between flanks
        problems, _ = self.lay_out()
        self.assertTrue(any("1800 bp" in p for p in problems), problems)   # flanks 500 bp out: 2,000 expected

    def test_flanks_sit_500_to_700_bp_from_the_window(self):
        left, right = h.flanks(self.ref, self.A)
        self.assertEqual(left, self.ref[10000 - 700:10000 - 500])
        self.assertEqual(right, self.ref[11000 + 500:11000 + 700])

    def test_snps_and_ns_at_the_window_edges_are_fine(self):
        # run 1 (#58): A closed from the fill reads keeps their SNPs just outside the window, and
        # B's Ns run a few bp past it; neither is Merlin's sequence, so flanks there never matched
        g = list(self.ref)
        for p in (9998, 11032):                                     # SNPs 2 and 33 bp outside A
            g[p] = "A" if g[p] != "A" else "C"
        g[19993:21013] = "N" * 1020                                 # B: 7 bp before, 13 bp after
        self.genome = "".join(g)
        problems, notes = self.lay_out()
        self.assertEqual(problems, [])
        self.assertIn("window B left open: the final genome holds 2000 bp between Merlin's flanks, 1020 N", notes)

    def test_b_joined_fails_check_4(self):
        self.joined.append((19690, 20705))
        problems, _ = self.lay_out()
        self.assertTrue(any("B" in p and "left open" in p for p in problems), problems)

    def test_a_flank_twice_fails_check_5(self):
        left_b = self.ref[20000 - 700:20000 - 500]
        self.genome = self.ref + left_b                   # a mis-splice leaves a duplicate flank
        problems, _ = self.lay_out()
        self.assertTrue(any("B" in p and "2 times" in p for p in problems), problems)

    def test_b_not_reported_fails_check_4(self):
        """#99: before the fix, notRefined.txt was never written, so nothing said B stayed open."""
        (self.refine / "notRefined.txt").write_text("")
        (self.sample / "logFile.log").write_text("Assembly sequence refining ended at 12:00")
        problems, _ = self.lay_out()
        self.assertTrue(any("B" in p and "notRefined.txt" in p for p in problems), problems)
        self.assertTrue(any("B" in p and "logFile.log" in p for p in problems), problems)

    def test_stage_5s_position_in_the_log_fails(self):
        """#296: right for stage 5's sequence, 300 bases out in the genome delivered."""
        self.log_gaps("19690-20705 (joinScaffolds_careful.py and joinScaffolds.py both failed)\n")
        problems, _ = self.lay_out()
        self.assertTrue(any("window B: left open at 20001-21000" in p and "#296" in p for p in problems), problems)

    def test_the_log_and_the_list_must_have_the_same_gaps(self):
        with open(str(self.sample / "logFile.log")) as fh:
            text = fh.read()
        (self.sample / "logFile.log").write_text(text + text)   # the warning given twice
        problems, _ = self.lay_out()
        self.assertTrue(any("2 gap warnings with 2 gaps, but notRefined.txt lists 1" in p for p in problems), problems)

    def test_a_in_the_log_fails(self):
        self.log_gaps("10021-10990 (x)\n", "19990-21015 (x)\n")
        problems, _ = self.lay_out()
        self.assertTrue(any("window A" in p and "logFile.log" in p for p in problems), problems)

    def test_a_near_end_report_fails(self):
        """#103: this run's genome thins out over its first and last few bases; stage 5 must skip
        those edge tapers, not report them as near-end gaps (which every sample would then get)."""
        with open(str(self.refine / "notRefined.txt"), "a") as fh:
            fh.write("1-3 (within 3 kb of a genome end, not tried)\n")
        problems, _ = self.lay_out()
        self.assertTrue(any("1-3" in p and "edge" in p for p in problems), problems)

    def test_a_reported_as_not_closed_fails_check_3(self):
        line = "9721-10690 (joinScaffolds_careful.py and joinScaffolds.py both failed)\n"
        with open(str(self.refine / "notRefined.txt"), "a") as fh:
            fh.write(line)
        problems, _ = self.lay_out()
        self.assertTrue(any("A" in p and "not closed" in p for p in problems), problems)


class Golden(unittest.TestCase):

    def test_gap_golden_is_committed_and_pins_one_open_gap(self):
        # blessed after three identical runs (#58): Merlin's length, A closed, B 1,020 N
        text = (REPO / "tests" / "expected" / "smoke_assembly_gap.fingerprint").read_text()
        self.assertIn("sha256=", text)
        self.assertIn("length=235645 bp  N=1020 ", text)

if __name__ == "__main__":
    unittest.main()
