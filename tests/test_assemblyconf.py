"""Assembly `.conf` loading (src/scripts/utils/assemblyconf.py), #15.

Before #15 `assemblyQt.py` read the conf by line position, so a reordered line shifted every field
(red on master, recorded on #15: a moved line named the sample folder `no/`; swapping minQualMean
and minLen filtered out every read; `YES` silently skipped stage 1; relative read paths were looked
up from the sample folder). The conf is now read by key and checked before any sample runs; the
rules (decided on #15) are tested here, on small confs written to a temporary folder.
"""

import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import assemblyconf  # noqa: E402

TEMPLATE = os.path.join(REPO, "tests", "fixtures", "smoke_assembly.conf.template")
READ_FILES = ("merlin_1.fastq", "merlin_2.fastq", "merlinVar_1.fastq", "merlinVar_2.fastq")


class ConfTestCase(unittest.TestCase):
    """A temporary folder with empty read files and helpers to write confs that name them."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.reads = os.path.join(self.dir, "reads")
        os.mkdir(self.reads)
        for name in READ_FILES:
            open(os.path.join(self.reads, name), "w").close()

    def template(self):
        """The smoke fixture conf, pointing at this test's read files."""
        with open(TEMPLATE) as fh:
            return fh.read().replace("@READS@", self.reads)

    def write(self, text, name="sample.conf"):
        path = os.path.join(self.dir, name)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def read(self, name):
        return os.path.join(self.reads, name)

    def without(self, *keys):
        return "".join(l for l in self.template().splitlines(True)
                       if not any(l.startswith(k + "\t") for k in keys))

    def problems(self, text, name="sample.conf"):
        path = self.write(text, name)
        with self.assertRaises(assemblyconf.ConfigError) as cm:
            assemblyconf.load(path)
        return cm.exception.problems


class LoadsTheFixture(ConfTestCase):

    def test_smoke_fixture_loads_into_typed_config(self):
        config = assemblyconf.load(self.write(self.template()))
        self.assertEqual(config.project_name, "merlin")
        self.assertEqual(config.read1, self.read("merlin_1.fastq"))
        self.assertEqual(config.read2, self.read("merlin_2.fastq"))
        self.assertEqual(config.read1_to_fill, self.read("merlinVar_1.fastq"))
        self.assertEqual(config.read2_to_fill, self.read("merlinVar_2.fastq"))
        self.assertIs(config.quality_filter, True)
        self.assertEqual((config.min_qual_mean, config.trim_left, config.trim_qual_right,
                          config.trim_qual_window, config.trim_qual_step, config.min_len),
                         (28, 7, 28, 30, 5, 50))
        self.assertEqual((config.denovo_assembly, config.scaffolding, config.first_consensus,
                          config.refine_assembly, config.second_consensus),
                         (True, True, True, True, True))

    def test_line_order_does_not_matter(self):
        # #15 red cases A and B: a moved or swapped line shifted every later field.
        lines = self.template().splitlines(True)
        reordered = self.write("".join(reversed(lines)), "reordered.conf")
        self.assertEqual(assemblyconf.load(reordered), assemblyconf.load(self.write(self.template())))

    def test_spaces_separate_key_and_value_like_a_tab(self):
        spaced = self.write(self.template().replace("\t", "   "), "spaced.conf")
        self.assertEqual(assemblyconf.load(spaced), assemblyconf.load(self.write(self.template())))

    def test_a_value_keeps_its_spaces(self):
        os.mkdir(os.path.join(self.dir, "my run"))
        with_space = os.path.join(self.dir, "my run", "s1_1.fastq")
        open(with_space, "w").close()
        text = self.template().replace(self.read("merlin_1.fastq"), with_space)
        self.assertEqual(assemblyconf.load(self.write(text)).read1, with_space)


class KeyRules(ConfTestCase):

    def test_missing_required_key_is_an_error(self):
        problems = self.problems(self.without("Read2_toAssemble"))
        self.assertEqual(problems, ["sample.conf: Read2_toAssemble is missing"])

    def test_key_without_value_is_an_error_naming_the_line(self):
        problems = self.problems(self.template().replace("minLen\t50", "minLen"))
        self.assertEqual(problems, ["sample.conf line 13: minLen has no value"])

    def test_unknown_key_is_an_error_with_a_hint(self):
        # A typo would otherwise show up only as "minQualMean is missing".
        problems = self.problems(self.template().replace("minQualMean\t", "minQualmean\t"))
        self.assertEqual(problems, ["sample.conf line 8: unknown key minQualmean (did you mean minQualMean?)"])

    def test_unknown_key_with_nothing_close_has_no_hint(self):
        problems = self.problems(self.template() + "Colour\tblue\n")
        self.assertEqual(problems, ["sample.conf line 24: unknown key Colour"])

    def test_duplicate_key_is_an_error_naming_both_lines(self):
        problems = self.problems(self.template() + "minLen\t40\n")
        self.assertEqual(problems, ["sample.conf line 24: minLen is given twice (also line 13)"])


class ValueRules(ConfTestCase):

    def test_switches_accept_yes_and_no_in_any_capitals(self):
        # #15 red case C: `YES` silently skipped stage 1.
        text = (self.template().replace("Reads_quality_filter\tyes", "Reads_quality_filter\tYES")
                .replace("Scaffolding\tyes", "Scaffolding\tNo"))
        config = assemblyconf.load(self.write(text))
        self.assertIs(config.quality_filter, True)
        self.assertIs(config.scaffolding, False)

    def test_switch_that_is_not_yes_or_no_is_an_error(self):
        problems = self.problems(self.template().replace("Denovo_assembly\tyes", "Denovo_assembly\tyse"))
        self.assertEqual(problems, ["sample.conf line 15: Denovo_assembly must be yes or no, not 'yse'"])

    def test_trim_settings_accept_no_meaning_skip(self):
        text = self.template().replace("trimLeft\t7", "trimLeft\tno").replace("minLen\t50", "minLen\tNo")
        config = assemblyconf.load(self.write(text))
        self.assertIsNone(config.trim_left)
        self.assertIsNone(config.min_len)

    def test_min_qual_mean_must_be_a_number(self):
        # runQualityFiltering.py passes it to prinseq unconditionally: `no` isn't an option.
        problems = self.problems(self.template().replace("minQualMean\t28", "minQualMean\tno"))
        self.assertEqual(problems, ["sample.conf line 8: minQualMean must be a whole number >= 0, not 'no'"])

    def test_filter_numbers_must_be_whole_and_not_negative(self):
        text = self.template().replace("trimLeft\t7", "trimLeft\t-3").replace("trimQualStep\t5", "trimQualStep\t2.5")
        self.assertEqual(self.problems(text), [
            "sample.conf line 9: trimLeft must be a whole number >= 0 or no, not '-3'",
            "sample.conf line 12: trimQualStep must be a whole number >= 0 or no, not '2.5'",
        ])

    def test_unicode_digits_are_not_numbers(self):
        problems = self.problems(self.template().replace("minLen\t50", "minLen\t5²"))
        self.assertEqual(problems, ["sample.conf line 13: minLen must be a whole number >= 0 or no, not '5²'"])

    def test_project_name_becomes_a_folder_so_no_slash_or_whitespace(self):
        # It names the sample folder and prefixes every output file.
        for bad in ("a/b", "my sample"):
            with self.subTest(bad=bad):
                problems = self.problems(self.template().replace("Project_name\tmerlin", "Project_name\t" + bad))
                self.assertEqual(problems, [
                    "sample.conf line 1: Project_name must not contain '/' or spaces, not %r" % bad])


class ReadPaths(ConfTestCase):

    def test_relative_paths_resolve_against_the_conf_folder(self):
        # #15 red case D: they were looked up from the sample folder, after the pipeline's chdir.
        text = self.template().replace(self.reads + "/", "reads/")
        config = assemblyconf.load(self.write(text))
        self.assertEqual(config.read1, self.read("merlin_1.fastq"))
        self.assertEqual(config.read2_to_fill, self.read("merlinVar_2.fastq"))

    def test_a_read_file_that_does_not_exist_is_an_error(self):
        os.remove(self.read("merlin_2.fastq"))
        problems = self.problems(self.template())
        self.assertEqual(problems, [
            "sample.conf line 3: Read2_toAssemble names a file that does not exist: %s" % self.read("merlin_2.fastq")])


class StageDependentKeys(ConfTestCase):

    FILTER_KEYS = ("minQualMean", "trimLeft", "trimQualRight", "trimQualWindow", "trimQualStep", "minLen")

    def test_filter_settings_may_be_left_out_when_filtering_is_off(self):
        text = self.without(*self.FILTER_KEYS).replace("Reads_quality_filter\tyes", "Reads_quality_filter\tno")
        config = assemblyconf.load(self.write(text))
        self.assertIs(config.quality_filter, False)
        self.assertIsNone(config.min_qual_mean)

    def test_filter_settings_are_required_when_filtering_is_on(self):
        problems = self.problems(self.without("minQualMean", "minLen"))
        self.assertEqual(problems, ["sample.conf: minQualMean is missing", "sample.conf: minLen is missing"])

    # The _toFill pair against Refine_assembly (table on #15).
    def test_to_fill_absent_with_refinement_on_is_an_error(self):
        problems = self.problems(self.without("Read1_toFill", "Read2_toFill"))
        self.assertEqual(problems, ["sample.conf: Refine_assembly is yes, so Read1_toFill and Read2_toFill "
                                    "are required (stage 5 fills gaps with them)"])

    def test_to_fill_absent_with_refinement_off_loads(self):
        text = self.without("Read1_toFill", "Read2_toFill").replace("Refine_assembly\tyes", "Refine_assembly\tno")
        config = assemblyconf.load(self.write(text))
        self.assertIsNone(config.read1_to_fill)
        self.assertIsNone(config.read2_to_fill)

    def test_to_fill_present_with_refinement_off_is_kept_and_must_exist(self):
        text = self.template().replace("Refine_assembly\tyes", "Refine_assembly\tno")
        self.assertEqual(assemblyconf.load(self.write(text)).read1_to_fill, self.read("merlinVar_1.fastq"))
        os.remove(self.read("merlinVar_1.fastq"))
        self.assertEqual(self.problems(text), [
            "sample.conf line 4: Read1_toFill names a file that does not exist: %s" % self.read("merlinVar_1.fastq")])

    def test_half_a_to_fill_pair_is_an_error_whatever_the_switch(self):
        for refine in ("yes", "no"):
            with self.subTest(refine=refine):
                text = self.without("Read2_toFill").replace("Refine_assembly\tyes", "Refine_assembly\t" + refine)
                self.assertEqual(self.problems(text), [
                    "sample.conf: Read1_toFill is given without Read2_toFill (give both or neither)"])


class Batch(ConfTestCase):

    def test_load_all_returns_each_config_in_order(self):
        a = self.write(self.template(), "a.conf")
        b = self.write(self.template().replace("Project_name\tmerlin", "Project_name\tsecond"), "b.conf")
        self.assertEqual([c.project_name for c in assemblyconf.load_all([a, b])], ["merlin", "second"])

    def test_load_all_reports_every_problem_in_every_conf(self):
        # Checked before any sample runs: one report, nothing runs (decided on #15).
        good = self.write(self.template(), "good.conf")
        bad1 = self.write(self.template().replace("Scaffolding\tyes", "Scaffolding\tmaybe"), "bad1.conf")
        bad2 = self.write(self.without("Project_name") + "Colour\tblue\n", "bad2.conf")
        with self.assertRaises(assemblyconf.ConfigError) as cm:
            assemblyconf.load_all([good, bad1, bad2])
        self.assertEqual(cm.exception.problems, [
            "bad1.conf line 17: Scaffolding must be yes or no, not 'maybe'",
            "bad2.conf line 23: unknown key Colour",
            "bad2.conf: Project_name is missing",
        ])

    def test_two_confs_with_the_same_project_name_are_reported_with_the_others(self):
        """#110: each sample's folder is named after its Project_name, so two samples with the same
        name share a folder and the second overwrites the first (red on master, recorded on #110)."""
        a = self.write(self.template(), "a.conf")
        bad = self.write(self.template().replace("Scaffolding\tyes", "Scaffolding\tmaybe"), "bad.conf")
        b = self.write(self.template(), "b.conf")
        with self.assertRaises(assemblyconf.ConfigError) as cm:
            assemblyconf.load_all([a, bad, b])
        self.assertEqual(cm.exception.problems, [
            "bad.conf line 17: Scaffolding must be yes or no, not 'maybe'",
            "b.conf: Project_name merlin is also used by a.conf (each sample needs its own name)",
        ])

    def test_same_name_confs_in_different_folders_are_told_apart_by_their_paths(self):
        """The #110 reproduction: a/sample.conf and b/sample.conf, both Project_name merlin."""
        paths = []
        for folder in ("a", "b"):
            os.mkdir(os.path.join(self.dir, folder))
            paths.append(self.write(self.template(), os.path.join(folder, "sample.conf")))
        with self.assertRaises(assemblyconf.ConfigError) as cm:
            assemblyconf.load_all(paths)
        self.assertEqual(cm.exception.problems, [
            "%s: Project_name merlin is also used by %s (each sample needs its own name)" % (paths[1], paths[0])])

    def test_a_file_that_is_not_text_is_reported_with_the_others(self):
        # e.g. reads picked by mistake in the file dialog: a problem in the report, not a crash.
        binary = os.path.join(self.dir, "reads.fastq.gz")
        with open(binary, "wb") as fh:
            fh.write(b"\x1f\x8b\x08\x00\xff\xfe\x80")
        bad = self.write(self.without("Project_name"), "bad.conf")
        with self.assertRaises(assemblyconf.ConfigError) as cm:
            assemblyconf.load_all([binary, bad])
        self.assertEqual(cm.exception.problems, [
            "reads.fastq.gz: not a text configuration file", "bad.conf: Project_name is missing"])

    def test_shipped_example_conf_is_in_the_format(self):
        # data/assembly.conf (trailing blank lines included) parses; only its placeholder read
        # paths fail, because they don't exist on this machine.
        problems = self.problems(open(os.path.join(REPO, "data", "assembly.conf")).read(), "assembly.conf")
        self.assertEqual(len(problems), 4)
        self.assertTrue(all("names a file that does not exist: /home/user/salvo/" in p for p in problems), problems)


class FilterSettingsForPrinseq(ConfTestCase):
    """qualityFiltering.conf gets the six settings from the checked config, in the order
    runQualityFiltering.py reads them, not copied from the user's lines (#15, option a)."""

    def test_written_in_the_order_runqualityfiltering_reads_them(self):
        config = assemblyconf.load(self.write(self.template()))
        self.assertEqual(assemblyconf.filter_lines(config), [
            "minQualMean\t28\n", "trimLeft\t7\n", "trimQualRight\t28\n",
            "trimQualWindow\t30\n", "trimQualStep\t5\n", "minLen\t50\n"])

    def test_reordered_or_spaced_conf_gives_the_same_lines(self):
        # #15 red case B: swapping minQualMean and minLen filtered out every read.
        text = self.template().replace("\t", " ")
        lines = text.splitlines(True)
        i, j = lines.index("minQualMean 28\n"), lines.index("minLen 50\n")
        lines[i], lines[j] = lines[j], lines[i]
        config = assemblyconf.load(self.write("".join(lines)))
        self.assertEqual(assemblyconf.filter_lines(config)[0], "minQualMean\t28\n")
        self.assertEqual(assemblyconf.filter_lines(config)[5], "minLen\t50\n")

    def test_a_skipped_trim_is_written_as_no(self):
        config = assemblyconf.load(self.write(self.template().replace("trimLeft\t7", "trimLeft\tNO")))
        self.assertEqual(assemblyconf.filter_lines(config)[1], "trimLeft\tno\n")


if __name__ == "__main__":
    unittest.main()
