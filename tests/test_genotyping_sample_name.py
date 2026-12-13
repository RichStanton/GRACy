"""Genotyping names a sample as its window's list does, whatever the read files' style (#294).

The name was the read 1 file's name less its last two characters. That suits `merlin_1.fastq`, but
`S12_R1_001.fastq` was `S12_R1_0` in the batch summary and the logs. It is now `readpairs.get_prefix`'s.
The output files keep their names, which start with the read 1 file's.
"""

import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tests"))

import test_mixed_infection  # noqa: E402
import batch  # noqa: E402  (test_mixed_infection put utils on the path)


class TheSampleName(test_mixed_infection.GenotypedSample):

    def test_each_accepted_style(self):
        for read1, read2, root in (("S12_1.fastq", "S12_2.fastq", "S12_1"),
                                   ("S12_1.fq", "S12_2.fq", "S12_1"),
                                   ("S12_R1_001.fastq", "S12_R2_001.fastq", "S12_R1_001"),
                                   ("S12_R1_001.fq", "S12_R2_001.fq", "S12_R1_001")):
            with self.subTest(read1=read1):
                lines = []
                # A mixed sample: its warning makes the summary name it.
                result = self.run_sample(
                    {("ul1", "G1"): 7, ("ul1", "G2"): 3, ("ul9", "G1"): 6, ("ul9", "G2"): 4},
                    log=lambda *a: lines.append(" ".join(map(str, a))), names=(read1, read2))
                self.assertEqual(result.name, "S12")
                self.assertIn("\n  S12: likely mixed infection", self.text(batch.SUMMARY_NAME))
                log = self.text(root + "_logFile.txt")   # the output files' names are unchanged
                self.assertTrue(os.path.isfile(os.path.join(self.out, root + "_IDCard.txt")))
                self.assertIn("Genotyping sample S12  started", log)
                self.assertIn("Genotyping gene ul1 for sample S12....", lines)


if __name__ == "__main__":
    unittest.main()
