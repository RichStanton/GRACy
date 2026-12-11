"""Coverage plots without a window (src/scripts/utils/coverageplot.py), #133.

Skipped where matplotlib isn't installed (CI). The reads filtering golden checks the plots themselves.
"""

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UTILS = os.path.join(REPO, "src", "scripts", "utils")

HAVE_MATPLOTLIB = importlib.util.find_spec("matplotlib") is not None


@unittest.skipUnless(HAVE_MATPLOTLIB, "needs matplotlib (the app env, src/condaApp)")
class APlot(unittest.TestCase):

    def test_four_files_and_no_qt(self):
        work = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, work)
        with open(os.path.join(work, "cov.txt"), "w") as fh:
            for i in range(1, 1001):
                fh.write("hcmv\t%d\t%d\n" % (i, i % 50))
        # A fresh interpreter with no display: pyplot's Qt backend would load PyQt5 (and abort).
        code = ("import sys; sys.path.insert(0, %r); from coverageplot import plot_coverage; "
                "plot_coverage('cov.txt', 'sampleA'); plot_coverage('cov.txt', 'sampleA_nh'); "
                "print(sorted(m for m in sys.modules if m.startswith('PyQt')))" % UTILS)
        env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "MPLBACKEND")}
        out = subprocess.run([sys.executable, "-c", code], cwd=work, env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "[]")
        made = sorted(n for n in os.listdir(work) if n != "cov.txt")
        self.assertEqual(made, sorted("%s_covPlot.%s" % (name, ext) for name in ("sampleA", "sampleA_nh")
                                      for ext in ("eps", "pdf", "png", "svg")))
        with open(os.path.join(work, "sampleA_covPlot.png"), "rb") as fh:
            self.assertEqual(fh.read(8), b"\x89PNG\r\n\x1a\n")
        with open(os.path.join(work, "sampleA_covPlot.svg")) as fh:
            self.assertIn("sampleA", fh.read())


if __name__ == "__main__":
    unittest.main()
