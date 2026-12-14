"""Fast tests for the annotation smoke harness's pure parts (tests/harness/smoke_annotation.py), #67.

The heavy run (the real annotation module, ~11 min per genome) is manual; these check that its
sanity checks accept a plausible annotation and catch the ways one goes wrong, and that the
inputs it prepares are the intended ones.
"""

import gzip
import shutil
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HARNESS = REPO / "tests" / "harness" / "smoke_annotation.py"


def load():
    import importlib.util
    spec = importlib.util.spec_from_file_location("smoke_annotation", str(HARNESS))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CODONS = {"M": "ATG", "A": "GCT", "K": "AAA", "S": "TCG", "W": "TGG", "*": "TAA"}


def coding(protein):
    return "".join(CODONS[aa] for aa in protein)


def gff_line(gene, kind="gene"):
    return "merlinGenome\tGRACy\t%s\t1\t300\t.\t+\t.\tID=%s_%s;Name=%s\n" % (kind, gene, kind, gene)


class SanityChecks(unittest.TestCase):

    def setUp(self):
        self.h = load()
        self.out = Path(tempfile.mkdtemp(prefix="ann_sanity_"))
        self.addCleanup(shutil.rmtree, str(self.out))

    def write(self, genes, proteins, warnings, name="g.fasta", leave_out=True):
        """`proteins`: every gene's; one with a stop inside is a pseudogene, left out of the proteins file
        unless `leave_out` is False."""
        pseudo = {g for g, p in proteins.items() if "*" in p[:-1]}
        (self.out / (name + "_annotation.gff")).write_text("".join(gff_line(g) for g in genes))
        (self.out / (name + "_proteins.fasta")).write_text("".join(
            ">%s +\n%s\n" % (g, p) for g, p in proteins.items() if not (leave_out and g in pseudo)))
        (self.out / (name + "_cds.fasta")).write_text("".join(
            ">%s +%s\n%s\n" % (g, " Note: Pseudo " if g in pseudo else "", coding(p)) for g, p in proteins.items()))
        (self.out / (name + "_annotationWarnings.txt")).write_text(warnings)

    def plausible(self, n=170):
        genes = list(self.h.CANONICAL_GENES) + ["X%d" % i for i in range(n - len(self.h.CANONICAL_GENES))]
        return genes, {g: "MAAAK*" for g in genes}

    def test_accepts_a_plausible_annotation(self):
        genes, prot = self.plausible()
        self.write(genes, prot, "A valid ORF has been found for gene UL55!\n\n")
        self.assertEqual(self.h.check_annotation(self.out, "g.fasta"), [])

    def test_flags_a_missing_canonical_gene(self):
        genes, prot = self.plausible()
        genes.remove("UL83")
        self.write(genes, prot, "")
        self.assertTrue(any("UL83" in p for p in self.h.check_annotation(self.out, "g.fasta")))

    def test_flags_too_few_genes(self):
        genes, prot = self.plausible(n=40)
        self.write(genes, prot, "")
        self.assertTrue(any("genes" in p for p in self.h.check_annotation(self.out, "g.fasta")))

    def test_reference_internal_stop_must_be_explained_in_the_warnings(self):
        genes, prot = self.plausible()
        prot["UL128"] = "MAA*KK*"
        name = "merlin_reference.fasta"
        self.write(genes, prot, "A valid ORF has been found for gene UL128!\n\n", name=name)
        self.assertTrue(any("UL128" in p for p in self.h.check_annotation(self.out, name)))
        self.write(genes, prot, "Gene UL128 is a pseudogene!\n"
                                "- The coding sequence is interrupted by an early stop codon: 3 aa, where the best-matching known version (X) has 6\n\n", name=name)
        self.assertEqual(self.h.check_annotation(self.out, name), [])

    def test_merlin_reference_must_have_exactly_the_expected_internal_stops(self):
        # Maintainer, 2026-12-05: a stop in UL128 is expected for the Merlin reference genome.
        genes, prot = self.plausible()
        stop_ok = "- The coding sequence is interrupted by an early stop codon: 3 aa, where the best-matching known version (X) has 6\n\n"
        name = "merlin_reference.fasta"
        self.write(genes, prot, "", name=name)                         # UL128 has no stop
        self.assertTrue(any("UL128" in p for p in self.h.check_annotation(self.out, name)))
        prot["UL128"] = "MAA*KK*"
        self.write(genes, prot, "Gene UL128 is a pseudogene!\n" + stop_ok, name=name)
        self.assertEqual(self.h.check_annotation(self.out, name), [])
        prot["UL97"] = "MAA*KK*"                                       # a new, unexpected stop
        self.write(genes, prot, "Gene UL128 is a pseudogene!\n" + stop_ok +
                   "Gene UL97 is a pseudogene!\n" + stop_ok, name=name)
        self.assertTrue(any("UL97" in p for p in self.h.check_annotation(self.out, name)))

    def test_an_internal_stop_must_be_explained_in_any_genome(self):
        genes, prot = self.plausible()
        prot["UL97"] = "MAA*KK*"
        reason = "- The coding sequence is interrupted by an early stop codon: 3 aa, where ...\n\n"
        self.write(genes, prot, "A valid ORF has been found for gene UL97!\n" + reason)   # its wording before #302
        self.assertTrue(any("UL97" in p for p in self.h.check_annotation(self.out, "g.fasta")))
        self.write(genes, prot, "Gene UL97 is a pseudogene!\n" + reason)
        self.assertEqual(self.h.check_annotation(self.out, "g.fasta"), [])

    def test_the_proteins_file_has_every_gene_but_the_pseudogenes(self):
        genes, prot = self.plausible()
        prot["UL97"] = "MAA*KK*"
        warnings = "Gene UL97 is a pseudogene!\n- ... interrupted by an early stop codon: 3 aa, ...\n\n"
        self.write(genes, prot, warnings, leave_out=False)
        self.assertTrue(any("UL97" in p for p in self.h.check_annotation(self.out, "g.fasta")))
        self.write(genes, prot, warnings)
        proteins = self.out / "g.fasta_proteins.fasta"
        proteins.write_text(proteins.read_text().replace(">UL55 +\nMAAAK*\n", ""))
        problems = self.h.check_annotation(self.out, "g.fasta")
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("UL55", problems[0])

    def test_the_non_coding_rnas_are_not_translated(self):
        genes, prot = self.plausible()
        self.write(genes, prot, "")
        with open(self.out / "g.fasta_cds.fasta", "a") as fh:
            fh.write(">RNA2.7 -\nTAATAATAA\n")
        with open(self.out / "g.fasta_annotation.gff", "a") as fh:
            fh.write("g\tGRACy\tlncRNA\t1\t9\t.\t-\t.\tID=RNA2.7_mRNA;Parent=RNA2.7_gene;Name=RNA2.7.1\n")
        self.assertEqual(self.h.check_annotation(self.out, "g.fasta"), [])

    def test_missing_output_file_is_a_problem(self):
        genes, prot = self.plausible()
        self.write(genes, prot, "")
        (self.out / "g.fasta_cds.fasta").unlink()
        self.assertTrue(any("_cds.fasta" in p for p in self.h.check_annotation(self.out, "g.fasta")))


class OutputsComparedAsWritten(unittest.TestCase):
    """#246: annotation's four outputs are fingerprinted byte for byte. They were compared in sorted form
    (GFF lines, FASTA records, and warnings lines since #238), because the module ran its loci in
    os.listdir() order, which differs between filesystems; that hid the very difference users saw. The
    loci now run in sorted order and each locus's warnings are one paragraph, so the files are the same
    on every machine, and the golden pins their order: a change of order or grouping is a change."""

    def setUp(self):
        self.h = load()
        self.d = Path(tempfile.mkdtemp(prefix="annot_fp_"))
        self.addCleanup(shutil.rmtree, str(self.d))

    def fp(self, name, text):
        (self.d / name).write_text(text)
        return self.h.fingerprints(self.d)[name]

    def test_the_same_warnings_grouped_differently_differ(self):
        name = "g.fasta_annotationWarnings.txt"
        a = "A valid ORF for gene UL119 after prediction refinement!\nA valid ORF has been found for gene UL25!\n\n" \
            "A valid ORF has been found for gene US30!\n\n"
        b = "A valid ORF has been found for gene UL25!\n\nA valid ORF for gene UL119 after prediction refinement!\n" \
            "A valid ORF has been found for gene US30!\n\n"
        self.assertNotEqual(self.fp(name, a), self.fp(name, b))

    def test_the_same_gff_lines_in_another_order_differ(self):
        name = "g.fasta_annotation.gff"
        a = "g\tGRACy\tgene\t1\t9\t.\t+\t.\tID=RL1_gene\ng\tGRACy\tgene\t20\t29\t.\t+\t.\tID=UL1_gene\n"
        b = "".join(reversed(a.splitlines(True)))
        self.assertNotEqual(self.fp(name, a), self.fp(name, b))

    def test_the_same_fasta_records_in_another_order_differ(self):
        for name in ("g.fasta_cds.fasta", "g.fasta_proteins.fasta"):
            self.assertNotEqual(self.fp(name, ">RL1\nATG\n>UL1\nATGA\n"), self.fp(name, ">UL1\nATGA\n>RL1\nATG\n"))

    def test_a_changed_message_differs(self):
        name = "g.fasta_annotationWarnings.txt"
        self.assertNotEqual(self.fp(name, "A valid ORF has been found for gene UL25!\n\n"),
                            self.fp(name, "A valid ORF has been found for gene UL26!\n\n"))


class Inputs(unittest.TestCase):

    def test_prepares_merlin_reference_and_the_merlinvar_golden_genome(self):
        h = load()
        d = Path(tempfile.mkdtemp(prefix="ann_inputs_"))
        self.addCleanup(shutil.rmtree, str(d))
        paths = h.prepare_inputs(d)
        self.assertEqual([p.name for p in paths], list(h.GENOMES))
        ref = (REPO / "data" / "merlinReference" / "hcmv_genome.fasta").read_bytes()
        self.assertEqual(paths[0].read_bytes(), ref)
        var = gzip.decompress((REPO / "tests" / "fixtures" / "annotation" / "merlinVar_genome.fasta.gz").read_bytes())
        self.assertEqual(paths[1].read_bytes(), var)
        # inputs live outside the module's working folder (it moves "<genome>*" out of its cwd)
        self.assertTrue(all(p.parent == d for p in paths))


class StopsAgainstReference(unittest.TestCase):
    """merlinVar (Merlin + ~3,900 SNPs) gains ~72 pseudogenes. Independent check: around each internal
    stop, the codons are those of Merlin's gene, in its reading frame, so a SNP made the stop or Merlin has
    it too; a misplaced or out-of-frame model gives stops anywhere else."""

    REF = "ATGTCGAAACGTGGATCCCATTTGACCGTACAGAATGGCTTCTGGCACTATTAA"   # 17 codons and a stop

    def setUp(self):
        self.h = load()
        self.out = Path(tempfile.mkdtemp(prefix="ann_ref_"))
        self.addCleanup(shutil.rmtree, str(self.out))

    def problems(self, cds, ref=REF):
        for genome, seq in (("ref.fasta", ref), ("var.fasta", cds)):
            (self.out / (genome + "_cds.fasta")).write_text(">G1 +\n%s\n" % seq if seq else "")
        return self.h.check_stops_against_reference(self.out, "var.fasta", "ref.fasta")

    def stop(self, codon, cds=REF):
        return cds[:3 * codon - 3] + "TAA" + cds[3 * codon:]

    def test_no_internal_stop(self):
        self.assertEqual(self.problems(self.REF), [])

    def test_a_snp_made_stop_is_accepted(self):
        for codon in (2, 8, 17):
            self.assertEqual(self.problems(self.stop(codon)), [], codon)

    def test_an_inherited_stop_is_accepted(self):
        self.assertEqual(self.problems(self.stop(8), self.stop(8)), [])

    def test_other_snps_nearby_are_accepted(self):
        cds = self.stop(8)
        self.assertEqual(self.problems(cds[:15] + "T" + cds[16:30] + "G" + cds[31:]), [])

    def test_a_moved_start_is_accepted(self):
        self.assertEqual(self.problems(self.stop(8)[9:]), [])
        self.assertEqual(self.problems("ATGGCTGCT" + self.stop(8)), [])

    def test_a_stop_in_an_out_of_frame_model_is_flagged(self):
        shifted = self.REF[1:]   # TGT CGA AAC ... with the stop it reads into
        self.assertEqual(len(self.problems(self.stop(8, shifted))), 1)

    def test_a_stop_in_another_sequence_is_flagged(self):
        problems = self.problems("ATG" + "GCAGTT" * 4 + "TAG" + "GCAGTT" * 4 + "TAA")
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("G1 has an internal stop at aa 10", problems[0])

    def test_a_stop_in_a_gene_the_reference_lacks_is_flagged(self):
        self.assertEqual(len(self.problems(self.stop(8), ref="")), 1)


class PositionsSpellTheCds(unittest.TestCase):
    """#300: a gene on the minus strand with an early stop was written at 4 bases, with ATG as its
    coding sequence. The bases at a gene's exons in the GFF must be its coding sequence; the GFF may
    have the stop codon as well, which isn't in the CDS file when the pipeline searched for it."""

    GENOME = "CC" + "ATGAAAGGG" + "TT" + "CCCTAA" + "CC" + "TTATTTCAT" + "CC"   # PLUS, then MINUS

    def setUp(self):
        self.h = load()
        self.out = Path(tempfile.mkdtemp(prefix="ann_pos_"))
        self.addCleanup(shutil.rmtree, str(self.out))

    def problems(self, exons, cds):
        """`exons`: (gene, start, end, strand, feature), as written in the GFF; a `pseudogene` is a
        misc_feature with the pipeline's note."""
        number, lines = {}, []
        for gene, start, end, strand, kind in exons:
            number[gene] = number.get(gene, 0) + 1
            line = "_mRNA" if kind == "lncRNA" else "_cds%d" % number[gene]
            note = ";Note:note=Stop codon interrupts coding sequence. Pseudo " if kind == "pseudogene" else ""
            lines.append("g\tGRACy\t%s\t%d\t%d\t.\t%s\t.\tID=%s%s;Parent=%s_mRNA%s\n"
                         % (kind.replace("pseudogene", "misc_feature"), start, end, strand, gene, line, gene, note))
        (self.out / "g.fasta_annotation.gff").write_text("".join(lines))
        (self.out / "g.fasta_cds.fasta").write_text("".join(">%s\n%s\n" % kv for kv in cds.items()))
        return self.h.check_positions(self.out, "g.fasta", self.GENOME)

    PLUS = [("PLUS", 3, 11, "+", "CDS"), ("PLUS", 14, 19, "+", "CDS")]
    MINUS = [("MINUS", 22, 30, "-", "CDS")]

    def test_accepts_a_gene_on_each_strand(self):
        self.assertEqual(self.problems(self.PLUS + self.MINUS,
                                       {"PLUS": "ATGAAAGGGCCCTAA", "MINUS": "ATGAAATAA"}), [])

    def test_accepts_a_stop_codon_that_only_the_gff_has(self):
        self.assertEqual(self.problems(self.PLUS + self.MINUS, {"PLUS": "ATGAAAGGGCCC", "MINUS": "ATGAAA"}), [])

    def test_bases_that_only_the_gff_has_must_be_a_stop_codon(self):
        self.assertEqual(len(self.problems(self.MINUS, {"MINUS": "ATG"})), 1)      # AAATAA more
        self.assertEqual(len(self.problems([("PLUS", 3, 11, "+", "CDS")], {"PLUS": "ATGAAA"})), 1)  # GGG more

    def test_flags_positions_that_spell_something_else(self):
        for exons, cds in ((self.MINUS, {"MINUS": "ATGAAATAG"}),
                           ([("MINUS", 27, 30, "-", "CDS")], {"MINUS": "ATG"})):     # #300's 4 bases
            problems = self.problems(exons, cds)
            self.assertEqual(len(problems), 1, problems)
            self.assertIn("MINUS", problems[0])

    def test_checks_pseudogenes_too(self):
        for kind in ("misc_feature", "pseudogene"):
            self.assertEqual(len(self.problems([("MINUS", 22, 30, "-", kind)], {"MINUS": "ATG"})), 1)

    def test_accepts_a_missing_last_codon_only_in_a_pseudogene(self):
        # #324: the GFF leaves the last 3 bases, normally the stop codon, out of a pseudogene's positions
        cds = {"MINUS": "ATGAAATAA"}
        self.assertEqual(self.problems([("MINUS", 25, 30, "-", "pseudogene")], cds), [])
        for kind in ("CDS", "misc_feature"):   # complete, incomplete
            self.assertEqual(len(self.problems([("MINUS", 25, 30, "-", kind)], cds)), 1)

    def test_checks_the_non_coding_rnas(self):
        # #304: those on the minus strand were written in the wrong direction
        for strand, right in (("+", "ATGAAAGGG"), ("-", "CCCTTTCAT")):
            rna = [("RNA2.7", 3, 11, strand, "lncRNA")]
            self.assertEqual(self.problems(rna, {"RNA2.7": right}), [])
            wrong = "CCCTTTCAT" if strand == "+" else "ATGAAAGGG"
            self.assertEqual(len(self.problems(rna, {"RNA2.7": wrong})), 1)
        # its last codon may not be missing, as a gene's stop may
        self.assertEqual(len(self.problems([("RNA4.9", 14, 19, "+", "lncRNA")], {"RNA4.9": "CCC"})), 1)

    def test_flags_a_gene_that_only_one_file_has(self):
        self.assertIn("PLUS", self.problems(self.PLUS, {})[0])
        self.assertIn("MINUS", self.problems([], {"MINUS": "ATGAAATAA"})[0])


class Export(unittest.TestCase):

    def test_snp_fixture_is_gzipped_and_byte_stable(self):
        # gzip.compress(mtime=) is Python 3.8+; the harness ran on 3.7 before #193
        h = load()
        out = Path(tempfile.mkdtemp(prefix="ann_exp_"))
        self.addCleanup(shutil.rmtree, str(out))
        for s in ("_annotation.gff", "_cds.fasta"):
            (out / ("merlin_reference.fasta" + s)).write_text("content %s\n" % s)
        a, b = out / "a", out / "b"
        h.export_snp_fixture(out, a)
        h.export_snp_fixture(out, b)
        names = sorted(p.name for p in a.iterdir())
        self.assertEqual(names, ["merlin_reference.fasta_annotation.gff.gz", "merlin_reference.fasta_cds.fasta.gz"])
        for n in names:
            self.assertEqual((a / n).read_bytes(), (b / n).read_bytes(), "gzip output must not embed a time")
            self.assertTrue(gzip.decompress((a / n).read_bytes()).startswith(b"content"))


class RunnerFilesAndFailover(unittest.TestCase):
    """#49: the command runner adds <genome>_logFile.txt, <genome>_tools.log and batch_summary.txt,
    none fingerprinted (the golden predates them); --with-failing-sample adds a genome that isn't FASTA,
    which must fail alone with a FAILED marker and no annotation. Since #225 GRACy's own input check
    refuses it (GenomeFileError) before makeblastdb sees it."""

    def setUp(self):
        self.h = load()
        self.d = Path(tempfile.mkdtemp(prefix="annot_runner_"))
        self.addCleanup(shutil.rmtree, str(self.d))

    def test_runner_files_are_not_fingerprinted(self):
        (self.d / "g.fasta_annotation.gff").write_text("g\tGRACy\tgene\t1\t9\t.\t+\t.\tName=UL54\n")
        before = self.h.fingerprints(self.d)
        (self.d / "g.fasta_logFile.txt").write_text("\n12:00:01 OK makeblastdb (0.1 s)\n")
        (self.d / "g.fasta_tools.log").write_text("=== 12:00:01 makeblastdb exit 0\n")
        (self.d / "batch_summary.txt").write_text("1 of 1 samples completed.\n")
        self.assertEqual(self.h.fingerprints(self.d), before)

    def test_broken_genome_is_not_fasta(self):
        path = self.h.write_broken_genome(self.d)
        self.assertEqual(path.name, self.h.BROKEN)
        self.assertNotIn(">", path.read_text())
        self.assertTrue(path.read_text().strip())

    MERLIN, VAR = "1 pseudogene: UL128", "2 pseudogenes: UL9, UL55; 1 incomplete gene: US12"

    def write(self, ok, failed, merlin=MERLIN, var=VAR, see="_annotationWarnings.txt", pseudo=(("UL128",), ("UL55", "UL9"))):
        for g, genes in zip(ok, pseudo):
            (self.d / (g + "_annotation.gff")).write_text("x\n")
            (self.d / (g + "_cds.fasta")).write_text(">UL83 -\nATG\n" + "".join(
                ">%s - Note: Pseudo \nATG\n" % gene for gene in genes))
        for g in failed:
            (self.d / (g + "_FAILED")).write_text(
                "GRACy: this sample FAILED (now)\nstage: gene models\nerror: GenomeFileError: %s is not a FASTA "
                "file: its first line doesn't start with '>'\n" % g)
        warned = [(g, w) for g, w in zip(ok, (merlin, var)) if w]
        (self.d / "batch_summary.txt").write_text(
            "%d of %d samples completed%s.\n" % (len(ok), len(ok) + len(failed),
                                                 ", %d with warnings" % len(warned) if warned else "")
            + "".join("Failed:\n  %s: GenomeFileError: no in stage gene models (see /o/x)\n" % g for g in failed)
            + ("Completed with warnings:\n" if warned else "")
            + "".join("  %s: %s (see /o/%s%s)\n" % (g, w, g, see) for g, w in warned))

    def test_the_summarys_warnings(self):
        good = list(self.h.GENOMES)
        self.write(good, [])
        self.assertEqual(self.h.check_batch(self.d, good, []), [])
        for change in ({"merlin": None}, {"var": None}, {"var": "1 pseudogene: UL9"}, {"see": "_logFile.txt"},
                       {"merlin": "1 pseudogene: UL128; 1 incomplete gene: RL6"},
                       {"pseudo": (("UL128",), ("UL9",))}):
            with self.subTest(change=change):
                self.write(good, [], **change)
                self.assertTrue(self.h.check_batch(self.d, good, []))

    def test_batch_outcome(self):
        good = list(self.h.GENOMES)
        self.write(good, [self.h.BROKEN])
        self.assertEqual(self.h.check_batch(self.d, good, [self.h.BROKEN]), [])
        self.assertTrue(self.h.check_batch(self.d, good, []))                       # summary says 2 of 3
        # The marker before #225: makeblastdb, not GRACy's input check, refused the genome.
        (self.d / (self.h.BROKEN + "_FAILED")).write_text(
            "GRACy: this sample FAILED (now)\nstage: gene models\ntool: makeblastdb\n")
        self.assertTrue(any("GenomeFileError" in p for p in self.h.check_batch(self.d, good, [self.h.BROKEN])))
        self.write([], [self.h.BROKEN])
        (self.d / (self.h.BROKEN + "_annotation.gff")).write_text("partial\n")
        self.assertTrue(any("annotation" in p for p in self.h.check_batch(self.d, good, [self.h.BROKEN])))


DRIVE_HEADLESS = r"""
import json, sys
sys.path.insert(0, %(utils)r)
import importlib.util
from pathlib import Path
spec = importlib.util.spec_from_file_location("smoke_annotation", %(harness)r)
h = importlib.util.module_from_spec(spec); spec.loader.exec_module(h)
import annotationpipeline
seen = {}
def fake(genomes, settings, log=print, on_sample=None):
    seen["genomes"] = [Path(g).name for g in genomes]
    seen["settings"] = {k: getattr(settings, k) for k in settings.__dataclass_fields__}
    return []
annotationpipeline.annotate_batch = fake
seen["out"] = str(h.run_once(Path(%(run_dir)r), failing=%(failing)r))
seen["qt"] = sorted(m for m in sys.modules if m.startswith("PyQt"))
print(json.dumps(seen))
"""


class DrivesThePipelineHeadless(unittest.TestCase):
    """#136: the harness calls annotate_batch itself, with no window and no Qt."""

    def drive(self, failing=False):
        import json, subprocess, sys
        run_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, run_dir)
        code = DRIVE_HEADLESS % {"utils": str(REPO / "src" / "scripts" / "utils"), "harness": str(HARNESS),
                                 "run_dir": run_dir, "failing": failing}
        out = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return run_dir, json.loads(out.stdout.strip().splitlines()[-1])

    def test_the_settings_the_window_would_build(self):
        run_dir, seen = self.drive()
        self.assertEqual(seen["genomes"], ["merlin_reference.fasta", "merlinVar_genome.fasta"])
        self.assertEqual(seen["settings"], {"batch_dir": run_dir + "/output", "installation_directory": str(REPO) + "/",
                                            "scratch_dir": run_dir + "/work"})
        self.assertEqual(seen["out"], run_dir + "/output")
        self.assertEqual(seen["qt"], [])

    def test_the_broken_genome_runs_first(self):
        _, seen = self.drive(failing=True)
        self.assertEqual(seen["genomes"], ["broken.fasta", "merlin_reference.fasta", "merlinVar_genome.fasta"])


class ThroughTheWindow(unittest.TestCase):
    """#141 --via-window: the batch runs through the real window, offscreen, on its worker thread."""

    def setUp(self):
        self.h = load()

    def window(self, **over):
        seen = {"dialog": ["Warning", "Annotation finished", "2 of 3 samples completed.\n..."],
                "ticks": 900, "max_gap": 0.2}
        seen.update(over)
        return seen

    def test_a_good_run_passes(self):
        self.assertEqual(self.h.check_window(self.window()), [])

    def test_no_dialog(self):
        self.assertIn("no end-of-batch dialog", self.h.check_window(self.window(dialog=None))[0])

    def test_the_wrong_dialog(self):
        for dialog in (["Information", "Annotation finished", "2 of 3 samples completed."],
                       ["Critical", "Annotation stopped", "Annotation stopped unexpectedly."],
                       ["Warning", "Annotation finished", "1 of 3 samples completed."]):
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
        self.assertIn("--via-window checks the --with-failing-sample batch", err.getvalue())

    def test_the_window_gets_the_smoke_settings_and_reports_its_dialog(self):
        import importlib.util, json, os, subprocess, sys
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
        # The same settings as the headless run, but the window, started from the genomes' folder,
        # works in a fresh scratch folder inside the output folder (#160), not where it was started.
        self.assertEqual(seen["genomes"], ["broken.fasta", "merlin_reference.fasta", "merlinVar_genome.fasta"])
        scratch = seen["settings"].pop("scratch_dir")
        self.assertEqual(seen["settings"], {"batch_dir": run_dir + "/output", "installation_directory": str(REPO) + "/"})
        self.assertEqual(os.path.dirname(scratch), run_dir + "/output")
        self.assertTrue(os.path.basename(scratch).startswith(".scratch_annotation_"), scratch)
        self.assertEqual(seen["out"], run_dir + "/output")
        self.assertEqual(seen["window"]["dialog"][:2], ["Information", "Annotation finished"])
        self.assertIn("PyQt5", " ".join(seen["qt"]))
        self.assertTrue(seen["cwd_kept"])


if __name__ == "__main__":
    unittest.main()
