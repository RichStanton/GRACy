"""Input FASTQ structure check (src/scripts/utils/fastqcheck.py), #86 / ADR-0006.

Every module that processes reads checks each sample's FASTQ pair before its first tool, so a
damaged file fails that sample with a clear message. The case it exists for: a file cut off exactly
at a line break, which prinseq drops silently (no ERROR: line, exit 0; #52's stderr check can't see
it). The tests run the check on small generated FASTQs.
"""

import gzip
import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import fastqcheck  # noqa: E402


def fastq_lines(n, mate=1, length=10):
    """n well-formed 4-line records, as a list of lines."""
    lines = []
    for i in range(1, n + 1):
        lines += ["@read%d/%d\n" % (i, mate), "A" * length + "\n", "+\n", "I" * length + "\n"]
    return lines


class CheckPair(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def write(self, name, lines):
        path = os.path.join(self.dir, name)
        with open(path, "w") as fh:
            fh.write("".join(lines))
        return path

    def test_a_good_pair_passes_and_returns_its_record_count(self):
        r1 = self.write("s_1.fastq", fastq_lines(600, mate=1))
        r2 = self.write("s_2.fastq", fastq_lines(600, mate=2))
        self.assertEqual(fastqcheck.check_pair(r1, r2), 600)

    def assertPairFails(self, lines1, *fragments):
        """Mate 1 written from lines1 (mate 2 is 600 good records) fails, naming each fragment."""
        r1 = self.write("s_1.fastq", lines1)
        r2 = self.write("s_2.fastq", fastq_lines(600, mate=2))
        with self.assertRaises(fastqcheck.FastqError) as cm:
            fastqcheck.check_pair(r1, r2)
        for fragment in fragments:
            self.assertIn(fragment, str(cm.exception))

    def test_a_file_cut_after_a_header_line_fails(self):
        """#52's gap: cut after line 2,401 (read 601's header only); prinseq keeps 600, no error."""
        self.assertPairFails(fastq_lines(601)[:2401],
                             "s_1.fastq: record 601 is incomplete (file ends after its header)")

    def test_a_record_missing_its_quality_line_fails(self):
        """#52's gap: cut after line 2,399 (read 600 has no quality line); prinseq keeps 599, no error."""
        self.assertPairFails(fastq_lines(600)[:2399],
                             "s_1.fastq: record 600 is incomplete (file ends before its quality line)")

    def test_a_file_cut_inside_a_quality_line_fails(self):
        self.assertPairFails(fastq_lines(3)[:11] + ["III"],
                             "s_1.fastq: record 3 has a quality line of length 3 but a sequence of length 10")

    def test_a_file_cut_inside_a_sequence_line_fails(self):
        self.assertPairFails(fastq_lines(3)[:9] + ["AAA"], "s_1.fastq: record 3 is incomplete")

    def test_a_quality_line_shorter_than_its_sequence_mid_file_fails(self):
        lines = fastq_lines(600)
        lines[4 * 2 + 3] = "IIIII\n"   # record 3
        self.assertPairFails(lines, "s_1.fastq: record 3 has a quality line of length 5 but a sequence of length 10")

    def test_a_record_not_starting_with_at_fails(self):
        lines = fastq_lines(600)
        lines[4] = "read2/1\n"
        self.assertPairFails(lines, "s_1.fastq: record 2 does not start with '@'")

    def test_a_record_without_plus_on_its_third_line_fails(self):
        lines = fastq_lines(600)
        lines[4 * 3 + 2] = "-\n"   # record 4
        self.assertPairFails(lines, "s_1.fastq: record 4 has no '+' on its third line")

    def test_mates_with_different_record_counts_fail(self):
        r1 = self.write("s_1.fastq", fastq_lines(600, mate=1))
        r2 = self.write("s_2.fastq", fastq_lines(599, mate=2))
        with self.assertRaises(fastqcheck.FastqError) as cm:
            fastqcheck.check_pair(r1, r2)
        self.assertIn("s_1.fastq has 600 records but s_2.fastq has 599", str(cm.exception))

    def test_damage_in_mate_2_names_mate_2(self):
        r1 = self.write("s_1.fastq", fastq_lines(600, mate=1))
        r2 = self.write("s_2.fastq", fastq_lines(601, mate=2)[:2401])
        with self.assertRaises(fastqcheck.FastqError) as cm:
            fastqcheck.check_pair(r1, r2)
        self.assertIn("s_2.fastq: record 601 is incomplete", str(cm.exception))

    def test_gzip_input_is_rejected_even_without_a_gz_name(self):
        """No module that processes reads accepts .fastq.gz (ADR-0006), so say so instead of
        letting a tool misread it."""
        r1 = os.path.join(self.dir, "s_1.fastq")
        with gzip.open(r1, "wt") as fh:
            fh.write("".join(fastq_lines(600, mate=1)))
        r2 = self.write("s_2.fastq", fastq_lines(600, mate=2))
        with self.assertRaises(fastqcheck.FastqError) as cm:
            fastqcheck.check_pair(r1, r2)
        self.assertIn("s_1.fastq: compressed input is not supported; decompress first", str(cm.exception))

    def test_a_gz_name_is_rejected_even_if_the_file_is_plain(self):
        r1 = self.write("s_1.fastq.gz", fastq_lines(600, mate=1))
        r2 = self.write("s_2.fastq.gz", fastq_lines(600, mate=2))
        with self.assertRaises(fastqcheck.FastqError) as cm:
            fastqcheck.check_pair(r1, r2)
        self.assertIn("s_1.fastq.gz: compressed input is not supported; decompress first", str(cm.exception))

    def test_blank_lines_at_the_end_of_a_file_are_ignored(self):
        """Tools accept a FASTQ that ends with blank lines, so the check does too (#86)."""
        r1 = self.write("s_1.fastq", fastq_lines(600, mate=1) + ["\n", "\r\n", "\n"])
        r2 = self.write("s_2.fastq", fastq_lines(600, mate=2))
        self.assertEqual(fastqcheck.check_pair(r1, r2), 600)

    def test_a_file_with_no_reads_is_refused_by_name(self):   # #289
        for empty in ([], ["\n", "\n"]):
            for names in (("neg_1.fastq",), ("neg_2.fastq",), ("neg_1.fastq", "neg_2.fastq")):
                with self.subTest(empty=empty, names=names):
                    pair = [self.write(name, empty if name in names else fastq_lines(600, mate=mate))
                            for mate, name in enumerate(("neg_1.fastq", "neg_2.fastq"), 1)]
                    with self.assertRaises(fastqcheck.FastqError) as cm:
                        fastqcheck.check_pair(*pair)
                    self.assertEqual(str(cm.exception), "%s: holds no reads" % names[0])

    def test_a_blank_line_between_records_fails(self):
        lines = fastq_lines(600)
        lines.insert(8, "\n")   # before record 3
        self.assertPairFails(lines, "s_1.fastq: record 3 does not start with '@'")

    def test_windows_line_endings_pass(self):
        r1 = self.write("s_1.fastq", [l.replace("\n", "\r\n") for l in fastq_lines(600, mate=1)])
        r2 = self.write("s_2.fastq", [l.replace("\n", "\r\n") for l in fastq_lines(600, mate=2)])
        self.assertEqual(fastqcheck.check_pair(r1, r2), 600)


if __name__ == "__main__":
    unittest.main()
