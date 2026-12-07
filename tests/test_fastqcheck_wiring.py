"""Every module that processes reads checks each sample's FASTQ pair first (#86, ADR-0006).

Source-level (the module GUIs can't be imported standalone): in each module's per-sample code the
check runs in stage "input check", after the sample's log and FAILED marker are set up (so a damaged
input is recorded like any other failure) and before the first tool or copy reads the files. Each
module's smoke test --with-failing-sample proves it end to end.
"""

import os
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(REPO, "src", "scripts")


def source(rel):
    with open(os.path.join(SCRIPTS, rel)) as fh:
        return fh.read()


class InputCheckWiring(unittest.TestCase):

    def assertChecksFirst(self, src, call, after, before):
        """`call` runs in stage "input check", after the text `after` and before the text `before`."""
        self.assertTrue("from fastqcheck import check_pair" in src, "module doesn't import check_pair")
        stage = src.index('ctx.stage = "input check"')
        at = src.index(call)
        self.assertLess(src.index(after), stage)
        self.assertLess(stage, at)
        self.assertLess(at, src.index(before))

    def test_reads_filtering(self):
        # The steps moved from the window to the pipeline module in #133, and into one function each in
        # #161: the reads are copied by _copy_reads, called after the check.
        self.assertChecksFirst(source(os.path.join("utils", "readsfilteringpipeline.py")),
                               "check_pair(dataset[0], dataset[1])",
                               after="ctx.logFile = logFile",
                               before="\n\t_copy_reads(s)")

    def test_genotyping(self):
        # The steps moved from the window to the pipeline module in #134.
        self.assertChecksFirst(source(os.path.join("utils", "genotypingpipeline.py")),
                               "check_pair(read1, read2)",
                               after="ctx.logFile = logFile",
                               before='runner.run("fastuniq"')

    def test_snp_calling(self):
        # The steps moved from the window to the pipeline module in #135.
        self.assertChecksFirst(source(os.path.join("utils", "snpcallingpipeline.py")),
                               "check_pair(read1, read2)",
                               after="ctx.logFile = logFile",
                               before="os.makedirs(sampleTempFolder, exist_ok=True)")

    def test_assembly_checks_both_read_pairs_its_conf_names(self):
        """The conf names the reads to assemble and the reads stage 5 fills gaps with; both are
        checked, whichever stages are switched on (the toFill pair once, if it's the same files).
        Since #15 the toFill pair may be left out when stage 5 is off; then there's nothing to check.
        Since #14 the sample runs in the headless pipeline: the check comes before stage 1's call."""
        src = source(os.path.join("utils", "assemblypipeline.py"))
        before = "\t_clean_reads(s)\n"
        self.assertChecksFirst(src, "check_pair(read1, read2)", after="ctx.logFile = logFile", before=before)
        self.assertChecksFirst(src, "check_pair(read1_toFill, read2_toFill)", after="ctx.logFile = logFile",
                               before=before)
        self.assertTrue("if read1_toFill is not None and (read1_toFill, read2_toFill) != (read1, read2):" in src,
                        "the toFill pair isn't checked as #86 and #15 require")


if __name__ == "__main__":
    unittest.main()
