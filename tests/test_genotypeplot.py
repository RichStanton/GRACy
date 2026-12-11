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


def write_cards(folder, n):
    """n ID cards, alternating one call and two calls per gene, ul9 with none."""
    cards = []
    for i in range(n):
        call = "\tG1\t1.0\t50\t3" if i % 2 == 0 else "\tG2A\t0.6\t40\t2\tG4\t0.4\t40\t2"
        cards.append(os.path.join(folder, "sample%02d_1_IDCard.txt" % i))
        with open(cards[-1], "w") as fh:
            fh.write("".join(g + (call if g != "ul9" else "") + "\n" for g in GENES))
    return cards


@unittest.skipUnless(importlib.util.find_spec("matplotlib") is not None, "needs matplotlib (the app env, src/condaApp)")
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


@unittest.skipUnless(importlib.util.find_spec("matplotlib") is not None, "needs matplotlib (the app env, src/condaApp)")
class ManyCards(unittest.TestCase):
    """#168: each ring was 0.07 inside the last, so the 15th card's inner disc had a negative radius
    (ValueError, which aborts the window), and the names left the panel from the 19th card."""

    def setUp(self):
        self.work = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.work)
        sys.path.insert(0, UTILS)
        import genotypeplot
        from matplotlib.figure import Figure
        self.plot, self.figures = genotypeplot.plot_genotypes, []
        old = Figure.savefig

        def keep(fig, *args, **kwargs):
            self.figures.append(fig)
            return old(fig, *args, **kwargs)
        Figure.savefig = keep
        self.addCleanup(setattr, Figure, "savefig", old)

    def draw(self, n):
        png = os.path.join(self.work, "plot%d.png" % n)
        self.plot(write_cards(self.work, n), png)
        with open(png, "rb") as fh:
            self.assertEqual(fh.read(8), b"\x89PNG\r\n\x1a\n")
        return self.figures[-1]

    def test_15_cards_are_drawn(self):
        self.draw(15)

    def test_50_cards_are_drawn_with_every_name_inside_the_panel_and_none_overlapping(self):
        fig = self.draw(50)
        rings, names = fig.axes
        renderer = fig.canvas.get_renderer()
        panel = names.get_window_extent(renderer)
        boxes = [t.get_window_extent(renderer) for t in names.texts]
        self.assertEqual([t.get_text() for t in names.texts], ["sample%02d_1_IDCard.txt" % i for i in range(50)])
        for t, box in zip(names.texts, boxes):
            self.assertTrue(panel.y0 <= box.y0 and box.y1 <= panel.y1, t.get_text())
        for upper, lower in zip(boxes, boxes[1:]):
            self.assertLessEqual(lower.y1, upper.y0 + 0.5)   # half a pixel: rounding
        radii = [w.r for w in rings.patches if hasattr(w, "r")]
        self.assertGreater(min(radii), 0)


if __name__ == "__main__":
    unittest.main()
