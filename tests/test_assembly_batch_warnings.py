"""#123: the assembly batch reports each completed sample's warnings in its summary.

Source-level: a sample only completes with the whole toolchain. Stages 5 and 6 add the warnings
(guards in test_gapreport.py and test_genomeends.py); this checks the batch loop, in the headless
pipeline since #14, hands them to the summary. The dialog's icon is checked by driving the window
(test_assembly_window.py). The end-to-end checks are the assembly smoke runs' summary checks.
"""

import os
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIPELINE = os.path.join(REPO, "src", "scripts", "utils", "assemblypipeline.py")


class BatchLoop(unittest.TestCase):

    def setUp(self):
        with open(PIPELINE) as fh:
            src = fh.read()
        # The batch's per-sample body is assemble_one since #234 (the batch and the runner share it).
        start = src.index("def assemble_one(")
        self.loop = src[start:src.index("def assemble_batch(", start)]

    def test_a_completed_sample_is_recorded_with_its_warnings(self):
        self.assertIn("return batch.record_success(ctx)", self.loop)
        self.assertNotIn("batch.SampleResult(ctx.name, ok=True)", self.loop)


if __name__ == "__main__":
    unittest.main()
