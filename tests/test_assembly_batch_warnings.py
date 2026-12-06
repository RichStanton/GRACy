"""#123: the assembly batch reports each completed sample's warnings in its summary.

Source-level, like test_assemblyconf_wiring.py (assemblyQt.py needs PyQt5 to import). Stages 5 and
6 add the warnings (guards in test_gapreport.py and test_genomeends.py); this checks the batch loop
hands them to the summary and the dialog's icon reflects them. The end-to-end checks are the
assembly smoke runs' summary checks.
"""

import os
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSEMBLY = os.path.join(REPO, "src", "scripts", "assembly", "assemblyQt.py")


class BatchLoop(unittest.TestCase):

    def setUp(self):
        with open(ASSEMBLY) as fh:
            src = fh.read()
        start = src.index("for cFile, config in zip(self.confFiles, configs):")
        self.loop = src[start:src.index("msg.exec_()", start)]

    def test_a_completed_sample_is_recorded_with_its_warnings(self):
        self.assertIn("results.append(batch.record_success(ctx))", self.loop)
        self.assertNotIn("batch.SampleResult(ctx.name, ok=True)", self.loop)

    def test_the_dialog_warns_for_warnings_as_well_as_failures(self):
        self.assertIn("QMessageBox.Information if batch.all_clean(results) else QMessageBox.Warning",
                      self.loop)


if __name__ == "__main__":
    unittest.main()
