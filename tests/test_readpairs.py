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


if __name__ == "__main__":
    unittest.main()
