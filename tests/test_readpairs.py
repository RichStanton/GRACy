"""Read pair names (src/scripts/utils/readpairs.py), shared by the modules that take paired FASTQs.

`get_prefix` came from the reads filtering window (#133); its `gz=True` form is ENA submission's
`getPrefix`, which takes only gzipped reads (#137). Stdlib only, so these run in CI.
"""

import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import readpairs  # noqa: E402


class GetPrefix(unittest.TestCase):

    def test_the_four_name_patterns(self):
        for name, prefix in (("/x/s1_1.fastq", "s1"), ("/x/s2_R1_001.fastq", "s2"), ("s3_1.fq", "s3"),
                             ("s4_R1_001.fq", "s4")):
            with self.subTest(name=name):
                self.assertEqual(readpairs.get_prefix(name), prefix)
        self.assertIsNone(readpairs.get_prefix("s5.fastq"))


class GetPrefixGz(unittest.TestCase):
    """ENA submission's form (#137): only the gzipped names, which the plain form would cut wrongly."""

    def test_the_four_gzipped_name_patterns(self):
        for name, prefix in (("/x/s1_1.fastq.gz", "s1"), ("/x/s2_R1_001.fastq.gz", "s2"), ("s3_1.fq.gz", "s3"),
                             ("s4_R1_001.fq.gz", "s4")):
            with self.subTest(name=name):
                self.assertEqual(readpairs.get_prefix(name, gz=True), prefix)

    def test_uncompressed_names_have_no_prefix(self):
        for name in ("s1_1.fastq", "s2_R1_001.fq", "s5.fastq.gz"):
            with self.subTest(name=name):
                self.assertIsNone(readpairs.get_prefix(name, gz=True))

    def test_the_plain_form_keeps_its_answer_for_a_gzipped_name(self):
        # Unchanged by #137: "_1.fastq" is found inside "_1.fastq.gz", leaving the ".gz" on.
        self.assertEqual(readpairs.get_prefix("/x/s1_1.fastq.gz"), "s1.gz")


class PairReads(unittest.TestCase):
    """#145: the chosen files are paired by name, not by position; anything that can't be paired is a
    problem naming its files."""

    def test_each_accepted_style(self):
        for one, two in (("x_1.fastq", "x_2.fastq"), ("x_R1_001.fastq", "x_R2_001.fastq"),
                         ("x_1.fq", "x_2.fq"), ("x_R1_001.fq", "x_R2_001.fq")):
            for gz in (False, True):
                one_, two_ = (one + ".gz", two + ".gz") if gz else (one, two)
                with self.subTest(one=one_, gz=gz):
                    self.assertEqual(readpairs.pair_reads(["/d/" + two_, "/d/" + one_], gz=gz),
                                     ([("/d/" + one_, "/d/" + two_)], []))

    def test_the_pairs_are_sorted_by_read_1_path(self):
        paths = ["/d/c_2.fq", "/d/a_1.fastq", "/d/b_R2_001.fastq", "/d/c_1.fq", "/d/a_2.fastq", "/d/b_R1_001.fastq"]
        pairs, problems = readpairs.pair_reads(paths)
        self.assertEqual(problems, [])
        self.assertEqual(pairs, [("/d/a_1.fastq", "/d/a_2.fastq"), ("/d/b_R1_001.fastq", "/d/b_R2_001.fastq"),
                                 ("/d/c_1.fq", "/d/c_2.fq")])

    def test_mates_may_be_in_different_folders(self):
        self.assertEqual(readpairs.pair_reads(["/one/x_1.fastq", "/two/x_2.fastq"]),
                         ([("/one/x_1.fastq", "/two/x_2.fastq")], []))

    def test_every_accepted_pair_gives_its_sample_through_get_prefix(self):
        paths = ["/d/s1_1.fastq", "/d/s1_2.fastq", "/d/s2_R1_001.fq", "/d/s2_R2_001.fq"]
        pairs, _ = readpairs.pair_reads(paths)
        self.assertEqual([readpairs.get_prefix(one) for one, _ in pairs], ["s1", "s2"])
        gz = [p + ".gz" for p in paths]
        pairs, _ = readpairs.pair_reads(gz, gz=True)
        self.assertEqual([readpairs.get_prefix(one, gz=True) for one, _ in pairs], ["s1", "s2"])

    def refused(self, paths, gz=False):
        """The pairs and problems for a selection expected to have problems."""
        pairs, problems = readpairs.pair_reads(paths, gz=gz)
        self.assertTrue(problems, "no problem found in %s" % paths)
        return pairs, problems

    def test_a_read_1_alone(self):
        _, problems = self.refused(["/d/a_1.fastq", "/d/a_2.fastq", "/d/b_1.fastq"])
        self.assertEqual(problems, ["/d/b_1.fastq: a read 1 with no read 2 (b_2.fastq)"])

    def test_a_read_2_alone(self):
        _, problems = self.refused(["/d/b_R2_001.fq.gz"], gz=True)
        self.assertEqual(problems, ["/d/b_R2_001.fq.gz: a read 2 with no read 1 (b_R1_001.fq.gz)"])

    def test_an_unrecognised_name(self):
        _, problems = self.refused(["/d/a_1.fastq", "/d/a_2.fastq", "/d/notes.fastq"])
        self.assertEqual(problems, ["/d/notes.fastq: not a read 1 or read 2 name"])

    def test_a_marker_in_the_middle_of_a_name_does_not_count(self):
        _, problems = self.refused(["/d/a_1.fastq.bak", "/d/a_2.fastq.bak"])
        self.assertEqual(problems, ["/d/a_1.fastq.bak: not a read 1 or read 2 name",
                                    "/d/a_2.fastq.bak: not a read 1 or read 2 name"])

    def test_uncompressed_names_are_not_read_names_when_gzipped_ones_are_expected(self):
        _, problems = self.refused(["/d/a_1.fastq", "/d/a_2.fastq"], gz=True)
        self.assertEqual(len(problems), 2)

    def test_mates_of_mixed_styles_are_refused(self):
        for one, two in (("x_1.fastq", "x_2.fq"), ("x_1.fastq", "x_R2_001.fastq")):
            with self.subTest(one=one, two=two):
                _, problems = self.refused(["/d/" + one, "/d/" + two])
                self.assertEqual(len(problems), 2)
                self.assertIn("/d/" + one + ": a read 1 with no read 2", problems[0])
                self.assertIn("/d/" + two + ": a read 2 with no read 1", problems[1])

    def test_two_pairs_giving_one_sample(self):
        # Their outputs would overwrite each other's.
        paths = ["/d/x_1.fastq", "/d/x_2.fastq", "/d/x_R1_001.fastq", "/d/x_R2_001.fastq"]
        _, problems = self.refused(paths)
        self.assertEqual(problems, ["/d/x_1.fastq, /d/x_R1_001.fastq: two pairs giving the same sample, x"])
        _, problems = self.refused(["/one/x_1.fq", "/one/x_2.fq", "/two/x_1.fq", "/two/x_2.fq"])
        self.assertEqual(problems, ["/one/x_1.fq, /two/x_1.fq: two pairs giving the same sample, x"])

    def test_every_problem_is_reported_in_path_order(self):
        _, problems = self.refused(["/d/c_2.fastq", "/d/a_1.fastq", "/d/a_2.fastq", "/d/b_1.fastq", "/d/z.txt"])
        self.assertEqual([p.split(":")[0] for p in problems], ["/d/b_1.fastq", "/d/c_2.fastq", "/d/z.txt"])

    def test_no_files_no_pairs_no_problems(self):
        self.assertEqual(readpairs.pair_reads([]), ([], []))


class AcceptedNames(unittest.TestCase):
    """The names listed in the window's dialog when a selection is refused (#145; today's list had a typo)."""

    def test_plain_and_gzipped(self):
        self.assertEqual(readpairs.accepted_names(), "Accepted names:\n"
                         "<sample>_1.fastq   <sample>_2.fastq\n<sample>_1.fq   <sample>_2.fq\n"
                         "<sample>_R1_001.fastq   <sample>_R2_001.fastq\n<sample>_R1_001.fq   <sample>_R2_001.fq")
        self.assertIn("<sample>_R1_001.fq.gz   <sample>_R2_001.fq.gz", readpairs.accepted_names(gz=True))
        self.assertEqual(readpairs.accepted_names(gz=True).count(".gz"), 8)


if __name__ == "__main__":
    unittest.main()
