"""The genotype plot without a window (src/scripts/utils/genotypeplot.py), #134.

Skipped where matplotlib isn't installed (CI). The genotyping golden checks the plot itself, byte for byte.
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
GENES = ["rl5a", "rl6", "rl12", "rl13", "ul1", "ul9", "ul11", "ul20", "ul73", "ul74", "ul120", "ul139", "ul146"]


@unittest.skipUnless(importlib.util.find_spec("matplotlib") is not None, "needs matplotlib (the bundled python)")
class APlot(unittest.TestCase):

    def test_two_id_cards_give_a_png_and_no_qt(self):
        work = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, work)
        cards = []
        for name, call in (("a", "\tG1\t1.0\t50\t3"), ("b", "\tG2A\t0.6\t40\t2\tG4\t0.4\t40\t2")):
            cards.append(os.path.join(work, name + "_1_IDCard.txt"))
            with open(cards[-1], "w") as fh:
                fh.write("".join(g + (call if g != "ul9" else "") + "\n" for g in GENES))   # ul9: no call
        # A fresh interpreter with no display: pyplot's Qt backend would load PyQt5 (and abort).
        code = ("import sys; sys.path.insert(0, %r); import genotypeplot; "
                "assert not [m for m in sys.modules if m.startswith('matplotlib')]; "
                "genotypeplot.plot_genotypes(%r, %r); "
                "print(sorted(m for m in sys.modules if m.startswith('PyQt')))"
                % (UTILS, cards, os.path.join(work, "plot.png")))
        env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "MPLBACKEND")}
        out = subprocess.run([sys.executable, "-c", code], env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip().splitlines()[-1], "[]")
        with open(os.path.join(work, "plot.png"), "rb") as fh:
            self.assertEqual(fh.read(8), b"\x89PNG\r\n\x1a\n")


if __name__ == "__main__":
    unittest.main()
