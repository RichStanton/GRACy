"""Creating an assembly batch's confs from read files (#191): `assemblyconf.plan_confs` and
`confs_from_reads`, and the `make_confs.py` command line over them.

Stdlib only (no Qt, no toolchain), so these run in CI. Each test makes a temporary folder of small
FASTQ files with the names under test.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import assemblyconf  # noqa: E402
import pathcheck  # noqa: E402

BUNDLED = os.path.join(REPO, "src", "scripts", "assembly", "assembly.conf")
SMOKE = os.path.join(REPO, "tests", "fixtures", "smoke_assembly.conf.template")
MAKE_CONFS = os.path.join(REPO, "src", "scripts", "assembly", "make_confs.py")
RECORD = "@r1/1\nACGT\n+\nIIII\n"


class ConfsTestCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.out = os.path.join(self.dir, "batch")
        os.mkdir(self.out)

    def reads(self, *prefixes, folder="reads"):
        """Both mates of each prefix in `folder`; the read 1 and read 2 paths, in order."""
        where = os.path.join(self.dir, folder)
        os.makedirs(where, exist_ok=True)
        paths = []
        for prefix in prefixes:
            for mate in ("1", "2"):
                path = os.path.join(where, "%s_%s.fastq" % (prefix, mate))
                with open(path, "w") as fh:
                    fh.write(RECORD)
                paths.append(path)
        return paths

    def plan(self, reads, **kwargs):
        kwargs.setdefault("out", self.out)
        return assemblyconf.plan_confs(reads, **kwargs)

    def only(self, plan):
        self.assertEqual(plan.problems, [])
        self.assertEqual(len(plan.confs), 1)
        return plan.confs[0]

    def fill_of(self, conf):
        return os.path.basename(conf.fill1) if conf.fill1 else None


class MatchingTheFillReads(ConfsTestCase):
    """Decision 1: a selected fill pair matches an assembly pair when the prefixes are equal or one is
    the other plus `_something`; the longest shared stem wins, a tie or no match is a problem."""

    def test_the_same_stem(self):
        conf = self.only(self.plan(self.reads("S12"), fill=self.reads("S12", folder="raw")))
        self.assertEqual(conf.fill1, os.path.join(self.dir, "raw", "S12_1.fastq"))
        self.assertEqual(conf.fill2, os.path.join(self.dir, "raw", "S12_2.fastq"))
        self.assertEqual(conf.fill_from, "selected")

    def test_the_assembly_name_is_longer(self):
        conf = self.only(self.plan(self.reads("S12_nh_tr"), fill=self.reads("S12", folder="raw")))
        self.assertEqual(self.fill_of(conf), "S12_1.fastq")

    def test_the_fill_name_is_longer(self):
        conf = self.only(self.plan(self.reads("sample134"), fill=self.reads("sample134_original")))
        self.assertEqual(self.fill_of(conf), "sample134_original_1.fastq")

    def test_the_longest_wins(self):
        conf = self.only(self.plan(self.reads("S1_rep2_nh_tr"), fill=self.reads("S1", "S1_rep2", folder="raw")))
        self.assertEqual(self.fill_of(conf), "S1_rep2_1.fastq")

    def test_the_same_stem_beats_a_longer_fill_name(self):
        conf = self.only(self.plan(self.reads("S12"), fill=self.reads("S12", "S12_original", folder="raw")))
        self.assertEqual(self.fill_of(conf), "S12_1.fastq")

    def test_a_tie_is_a_problem(self):
        assembly = self.reads("S12")
        plan = self.plan(assembly, fill=self.reads("S12_a", "S12_b", folder="raw"))
        self.assertEqual(len(plan.problems), 1)
        self.assertTrue(plan.problems[0].startswith(assembly[0] + ": "), plan.problems)
        self.assertIn("S12_a_1.fastq", plan.problems[0])
        self.assertIn("S12_b_1.fastq", plan.problems[0])

    def test_no_match_is_a_problem(self):
        assembly = self.reads("S12", "S13")
        plan = self.plan(assembly, fill=self.reads("S12", folder="raw"))
        self.assertEqual(len(plan.problems), 1)
        self.assertTrue(plan.problems[0].startswith(assembly[2] + ": no fill reads match"), plan.problems)

    def test_a_prefix_that_isnt_a_whole_part_doesnt_match(self):
        plan = self.plan(self.reads("S1"), fill=self.reads("S12", folder="raw"))
        self.assertEqual(len(plan.problems), 1)
        self.assertIn("no fill reads match", plan.problems[0])

    def test_unused_fill_pairs_are_reported_but_not_a_problem(self):
        fill = self.reads("S12", "S99", folder="raw")
        plan = self.plan(self.reads("S12"), fill=fill)
        self.assertEqual(plan.problems, [])
        self.assertEqual(plan.unused_fill, ["%s: fill reads no sample uses" % fill[2]])

    def test_the_fill_reads_must_pair(self):
        fill = self.reads("S12", folder="raw")
        reads = self.reads("S12")
        plan = self.plan(reads, fill=fill[:1])
        self.assertEqual(plan.problems, ["%s: a read 1 with no read 2 (S12_2.fastq)" % fill[0],
                                         "%s: no fill reads match S12" % reads[0]])


class TheDefaultFillReads(ConfsTestCase):
    """Decision 1, no fill reads selected: the `_dd` sibling (GRACy's reads filtering naming),
    otherwise the assembly reads themselves; or none, with refinement off."""

    def test_the_dd_sibling(self):
        both = self.reads("S_nh_tr", "S_nh_tr_dd")
        conf = self.only(self.plan(both[2:]))
        self.assertEqual(conf.fill1, both[0])
        self.assertEqual(conf.fill2, both[1])
        self.assertEqual(conf.fill_from, "_dd sibling")

    def test_otherwise_the_assembly_reads(self):
        reads = self.reads("S_nh_tr_dd")
        conf = self.only(self.plan(reads))
        self.assertEqual((conf.fill1, conf.fill2), tuple(reads))
        self.assertEqual(conf.fill_from, "same as assembly")

    def test_no_fill_turns_refinement_off(self):
        conf = self.only(self.plan(self.reads("S12"), no_fill=True))
        self.assertEqual((conf.fill1, conf.fill2, conf.fill_from), (None, None, "none"))
        plan, written = assemblyconf.confs_from_reads(self.reads("S13"), no_fill=True, out=self.out)
        config = assemblyconf.load(written[0])
        self.assertFalse(config.refine_assembly)
        self.assertIsNone(config.read1_to_fill)
        with open(written[0]) as fh:
            self.assertNotIn("toFill", fh.read())


class TheNames(ConfsTestCase):
    """Decision 2: Project_name is the assembly prefix without trailing reads filtering codes."""

    def test_the_codes_are_removed(self):
        for prefix, name in (("S12_nh_tr_dd", "S12"), ("S12_dd_nh", "S12"), ("S12_tr", "S12"), ("S12", "S12")):
            with self.subTest(prefix=prefix):
                conf = self.only(self.plan(self.reads(prefix, folder=prefix), no_fill=True))
                self.assertEqual(conf.name, name)
                self.assertEqual(conf.conf_path, os.path.join(self.out, name + ".conf"))

    def test_a_labs_own_suffix_stays(self):
        self.assertEqual(self.only(self.plan(self.reads("S1_rep2_nh_tr"), no_fill=True)).name, "S1_rep2")

    def test_the_fill_reads_never_name_the_sample(self):
        conf = self.only(self.plan(self.reads("sample134"), fill=self.reads("sample134_original")))
        self.assertEqual(conf.name, "sample134")

    def test_two_pairs_giving_one_name(self):
        reads = self.reads("S12_nh_tr", "S12_nh_tr_dd")
        plan = self.plan(reads, no_fill=True)
        self.assertEqual(plan.problems, ["%s, %s: two pairs giving the same name, S12" % (reads[0], reads[2])])

    def test_a_space_in_the_name(self):
        reads = self.reads("S 12")
        plan = self.plan(reads, no_fill=True)
        self.assertEqual(len(plan.problems), 1)
        self.assertTrue(plan.problems[0].startswith(reads[0] + ": "), plan.problems)
        self.assertIn("'S 12'", plan.problems[0])

    def test_a_name_the_tools_cant_handle_names_the_read_file(self):
        # #284: refused, never changed: two names could become one.
        for name, why in (("S1&S2", '"&"'), ("Zoë", '"ë"'), ("S1 (b)", 'a space, "(" or ")"')):
            with self.subTest(name=name):
                reads = self.reads(name)
                plan = self.plan(reads, no_fill=True)
                self.assertEqual(plan.problems, [
                    "%s: the name %r can't be a Project_name (it must not contain %s): rename the read files"
                    % (reads[0], name, why)])

    def test_unpaired_and_gzipped_reads(self):
        reads = self.reads("S12")
        gz = os.path.join(self.dir, "reads", "S13_1.fastq.gz")
        open(gz, "w").close()
        plan = self.plan(reads[:1] + [gz], no_fill=True)
        self.assertEqual(len(plan.problems), 2)
        self.assertIn("a read 1 with no read 2", plan.problems[0])
        self.assertEqual(plan.problems[1], "%s: gzipped (assembly takes uncompressed reads: decompress first)" % gz)

    def test_no_reads(self):
        self.assertEqual(self.plan([]).problems, ["No assembly reads selected"])


class TheTemplate(ConfsTestCase):
    """Decision 3: the template's 12 settings, comments and order are copied; its name and read paths
    are always replaced. The bundled template is the default. A bad template is reported."""

    def write(self, text, name="lab.conf"):
        path = os.path.join(self.dir, name)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def test_the_bundled_template_is_the_default(self):
        self.assertEqual(os.path.abspath(assemblyconf.DEFAULT_TEMPLATE), BUNDLED)

    def test_settings_and_comments_copied_paths_and_name_replaced(self):
        with open(BUNDLED) as fh:
            template = fh.read().replace("minLen\t50", "minLen\t60")
        reads = self.reads("S12")
        fill = self.reads("S12_original")
        plan, written = assemblyconf.confs_from_reads(reads, fill=fill, template=self.write(template), out=self.out)
        self.assertEqual(written, [os.path.join(self.out, "S12.conf")])
        with open(written[0]) as fh:
            text = fh.read()
        expected = template.splitlines(True)
        expected[:5] = ["Project_name\tS12\n", "Read1_toAssemble\t%s\n" % reads[0], "Read2_toAssemble\t%s\n" % reads[1],
                        "Read1_toFill\t%s\n" % fill[0], "Read2_toFill\t%s\n" % fill[1]]
        self.assertEqual(text, "".join(expected))
        self.assertEqual(assemblyconf.load(written[0]).min_len, 60)

    def test_keys_in_another_order_are_replaced_where_they_are(self):
        template = self.write("#mine\nReads_quality_filter\tno\nProject_name\tx\nDenovo_assembly\tyes\n"
                              "Scaffolding\tyes\nFirst_Consensus_call\tyes\nRefine_assembly\tno\n"
                              "Second_consensus_call\tno\n")
        reads = self.reads("S12")
        plan, written = assemblyconf.confs_from_reads(reads, no_fill=True, template=template, out=self.out)
        with open(written[0]) as fh:
            self.assertEqual(fh.read(), "Read1_toAssemble\t%s\nRead2_toAssemble\t%s\n#mine\nReads_quality_filter\tno\n"
                             "Project_name\tS12\nDenovo_assembly\tyes\nScaffolding\tyes\nFirst_Consensus_call\tyes\n"
                             "Refine_assembly\tno\nSecond_consensus_call\tno\n" % tuple(reads))

    def test_a_bad_template_is_reported(self):
        with open(BUNDLED) as fh:
            template = self.write(fh.read().replace("minQualMean\t28", "minQualMean\thigh"))
        plan = self.plan(self.reads("S12"), template=template)
        self.assertEqual(plan.problems, ["template lab.conf line 8: minQualMean must be a whole number >= 0, not 'high'"])

    def test_a_missing_template(self):
        missing = os.path.join(self.dir, "none.conf")
        self.assertEqual(self.plan(self.reads("S12"), template=missing).problems,
                         ["template %s: no such file" % missing])


class TheOutputFolder(ConfsTestCase):
    """Decision 3: chosen by the user, no default; an existing conf is never overwritten; an existing
    sample folder is only marked."""

    def test_a_blank_folder_is_refused(self):
        self.assertEqual(self.plan(self.reads("S12"), out="  ").problems, ["No output folder selected"])

    def test_a_folder_the_tools_cant_handle_is_refused_and_nothing_written(self):
        # #284: the reads' folder may have such a path; the output folder may not.
        out = os.path.join(self.dir, "Smith & Jones")
        plan, written = assemblyconf.confs_from_reads(self.reads("S12", folder="my (reads)"), out=out)
        self.assertEqual(plan.problems, [pathcheck.folder_problem(out, pathcheck.ASSEMBLY)])
        self.assertIn('contains a space and "&"', plan.problems[0])
        self.assertEqual(written, [])
        self.assertFalse(os.path.exists(out))

    def test_an_existing_conf_is_refused_and_nothing_written(self):
        existing = os.path.join(self.out, "S12.conf")
        with open(existing, "w") as fh:
            fh.write("mine\n")
        plan, written = assemblyconf.confs_from_reads(self.reads("S12", "S13"), out=self.out)
        self.assertEqual(plan.problems, ["%s: already exists (never overwritten)" % existing])
        self.assertEqual(written, [])
        self.assertEqual(sorted(os.listdir(self.out)), ["S12.conf"])
        with open(existing) as fh:
            self.assertEqual(fh.read(), "mine\n")

    def test_an_existing_sample_folder_is_marked(self):
        os.mkdir(os.path.join(self.out, "S12"))
        plan = self.plan(self.reads("S12", "S13"))
        self.assertEqual(plan.problems, [])
        self.assertEqual([c.has_output for c in plan.confs], [True, False])
        self.assertIn("already has output; stages switched on will re-run", assemblyconf.format_preview(plan))

    def test_the_paths_written_are_absolute(self):
        reads = self.reads("S12")
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.dir)
        plan, written = assemblyconf.confs_from_reads([os.path.relpath(p) for p in reads], out="batch")
        config = assemblyconf.load(os.path.join(self.out, "S12.conf"))
        self.assertEqual((config.read1, config.read2), tuple(reads))
        with open(written[0]) as fh:
            self.assertIn("Read1_toAssemble\t%s\n" % reads[0], fh.read())


class ARoundTrip(ConfsTestCase):
    """Every created conf passes the batch check, and the bundled template gives the hand-written
    smoke conf's settings."""

    def test_every_conf_passes_load_all(self):
        plan, written = assemblyconf.confs_from_reads(self.reads("A_nh_tr", "A_nh_tr_dd", "B", "C_dd")[2:],
                                                      out=self.out)
        self.assertEqual(plan.problems, [])
        configs = assemblyconf.load_all(written)
        self.assertEqual([c.project_name for c in configs], ["A", "B", "C"])

    def test_the_smoke_conf(self):
        reads = self.reads("merlin", "merlin_original")
        with open(SMOKE) as fh:
            text = fh.read().replace("@READS@", os.path.join(self.dir, "reads")).replace("merlinVar", "merlin_original")
        hand = os.path.join(self.dir, "hand.conf")
        with open(hand, "w") as fh:
            fh.write(text)
        plan, written = assemblyconf.confs_from_reads(reads[:2], fill=reads[2:], out=self.out)
        self.assertEqual(assemblyconf.load(written[0]), assemblyconf.load(hand))


class TheCommandLine(ConfsTestCase):
    """Decision 5: make_confs.py prints the preview and problems, exits 1 on any problem."""

    def run_script(self, *args):
        return subprocess.run([sys.executable, MAKE_CONFS] + list(args), capture_output=True, text=True)

    def test_it_writes_the_confs(self):
        reads = self.reads("S12_nh_tr", "S12_nh_tr_dd")
        done = self.run_script("--reads", *reads[2:], "--out", self.out)
        self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
        self.assertEqual(os.listdir(self.out), ["S12.conf"])
        self.assertIn("S12", done.stdout)
        self.assertIn("_dd sibling", done.stdout)
        self.assertIn(os.path.join(self.out, "S12.conf"), done.stdout)

    def test_a_problem_exits_1_and_writes_nothing(self):
        reads = self.reads("S12_nh_tr", "S12_nh_tr_dd")
        done = self.run_script("--reads", *reads, "--no-fill", "--out", self.out)
        self.assertEqual(done.returncode, 1)
        self.assertIn("two pairs giving the same name, S12", done.stdout + done.stderr)
        self.assertEqual(os.listdir(self.out), [])


if __name__ == "__main__":
    unittest.main()
