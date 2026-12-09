"""Assembly reads picard's mean insert size by column name, not by line 8 column 6 (#196).

picard 3 (htsjdk 5) may write a different number of comment lines above the metrics table, so the
value is found from the header row `MEDIAN_INSERT_SIZE …` and its `MEAN_INSERT_SIZE` column. The
fixtures are real `CollectInsertSizeMetrics` outputs for the same smoke-test reads."""

import os
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import assemblypipeline  # noqa: E402

FIXTURES = os.path.join(REPO, "tests", "fixtures", "insert_size")


def _write(text):
    fd, path = tempfile.mkstemp(suffix=".txt")
    with os.fdopen(fd, "w") as f:
        f.write(text)
    return path


class TestInsertSize(unittest.TestCase):

    def test_picard_2_21_metrics_give_the_mean_insert_size(self):
        self.assertEqual(assemblypipeline.insert_size(os.path.join(FIXTURES, "picard_2.21.9.txt")), "484.439328")

    def test_picard_3_5_metrics_give_the_same_number(self):
        self.assertEqual(assemblypipeline.insert_size(os.path.join(FIXTURES, "picard_3.5.0.txt")), "484.439328")

    def test_the_table_is_found_wherever_it_starts(self):
        with open(os.path.join(FIXTURES, "picard_2.21.9.txt")) as f:
            text = f.read()
        path = _write("## an extra comment\n# and another\n\n" + text)
        self.addCleanup(os.remove, path)
        self.assertEqual(assemblypipeline.insert_size(path), "484.439328")

    def test_the_column_is_found_by_name(self):
        path = _write("## METRICS CLASS\tpicard.analysis.InsertSizeMetrics\n"
                      "MEDIAN_INSERT_SIZE\tMEAN_INSERT_SIZE\tREAD_PAIRS\n"
                      "300\t301.5\t10\n")
        self.addCleanup(os.remove, path)
        self.assertEqual(assemblypipeline.insert_size(path), "301.5")

    def test_no_table_raises_the_old_error(self):
        for text in ("", "## METRICS CLASS\tpicard.analysis.InsertSizeMetrics\nMEDIAN_INSERT_SIZE\tMEAN_INSERT_SIZE\n",
                     "MEDIAN_INSERT_SIZE\tREAD_PAIRS\n300\t10\n", "MEDIAN_INSERT_SIZE\tMEAN_INSERT_SIZE\n300\t\n"):
            path = _write(text)
            self.addCleanup(os.remove, path)
            with self.subTest(text=text), self.assertRaisesRegex(RuntimeError, "no insert size in insert_size_metrics.txt"):
                assemblypipeline.insert_size(path)

    def test_both_sites_use_it(self):
        with open(os.path.join(REPO, "src", "scripts", "utils", "assemblypipeline.py")) as f:
            source = f.read()
        self.assertEqual(source.count('insert_size("insert_size_metrics.txt")'), 2)
        self.assertNotIn("metricLines[7]", source)


if __name__ == "__main__":
    unittest.main()
