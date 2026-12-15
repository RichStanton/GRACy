"""SNP calling runs its tools through the command runner (#48, ADR-0004).

SourceGuard: no os.system(), exit() or time.sleep() left in snpCallingQt.py, the pipeline it calls
(utils/snpcallingpipeline.py, moved from the window in #135). Its helper utils/trimPolyN.py, whose `mv`s
could fail silently, was replaced by utils/polytails.py, in-process, in #337. No deps.

Deliverables (#82, #73), source-level; the smoke test checks the real files:
- the BAM delivered is the one lofreq called from (`_markedDuplicates.bam`), under the name users
  already get (`<sample>_alignment_sorted.bam`), indexed, for both Deduplication settings;
- the SNP table is moved to `<sample>_snpTable.txt` (each sample's is named file2Plot_snpTable.txt);
- no `"./"+outputFolder` move (it never matched the absolute folder, so the table was deleted) and no
  conditional "move if present".
"""

import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDER = os.path.join(REPO, "src", "scripts", "snpCalling")
PIPELINE = os.path.join(REPO, "src", "scripts", "utils", "snpcallingpipeline.py")   # the steps, since #135


class SourceGuard(unittest.TestCase):

    def test_no_os_system_exit_or_sleep(self):
        for rel in ("snpCallingQt.py", PIPELINE):
            bad = []
            for n, line in enumerate(open(os.path.join(FOLDER, rel)).read().split("\n"), 1):
                code = line.split("#", 1)[0]
                if ("os.system(" in code or "time.sleep(" in code
                        or re.search(r"(?<![\w.])(sys\.)?exit\(", code)) and "app.exec_()" not in code:
                    bad.append("%d: %s" % (n, line.strip()))
            self.assertEqual(bad, [], rel)


class Deliverables(unittest.TestCase):

    def setUp(self):
        self.src = open(PIPELINE).read()

    def test_bam_lofreq_used_is_indexed_and_delivered(self):
        marked = 'sampleTempFolder+"/"+sampleName+"_markedDuplicates.bam"'
        self.assertIn('runner.run("samtools", "index", %s)' % marked, self.src)
        self.assertIn('shutil.move(%s, os.path.join(outputFolder, sampleName+"_alignment_sorted.bam"))' % marked, self.src)
        self.assertIn('shutil.move(%s+".bai", os.path.join(outputFolder, sampleName+"_alignment_sorted.bam.bai"))' % marked,
                      self.src)

    def test_bam_is_indexed_before_lofreq(self):
        """With Deduplication = No nothing indexed the BAM, and `lofreq call-parallel` needs an index:
        it exited 1 ("fail to load the index"), hidden by os.system before #48, so No never called SNPs."""
        index = self.src.index('runner.run("samtools", "index", sampleTempFolder+"/"+sampleName+"_markedDuplicates.bam")')
        self.assertLess(index, self.src.index('runner.run("lofreq", "call-parallel"'))
        self.assertGreater(index, self.src.index('sampleName+"_alignment_sorted.bam", sampleTempFolder+"/"+sampleName+"_markedDuplicates.bam")'))

    def test_snp_table_is_delivered_per_sample(self):
        self.assertIn('shutil.move(sampleTempFolder+"/file2Plot_snpTable.txt", '
                      'os.path.join(outputFolder, sampleName+"_snpTable.txt"))', self.src)

    def test_no_relative_output_folder_or_optional_moves(self):
        self.assertNotIn('"./"+outputFolderText', self.src)
        self.assertNotIn("leftovers", self.src)
        self.assertNotIn('if os.path.isfile(sampleTempFolder+"/"+sampleName+"_alignment_sorted.bam")', self.src)


if __name__ == "__main__":
    unittest.main()
