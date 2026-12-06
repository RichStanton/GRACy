"""The launcher window scales with the same factor as the module windows (#108).

src/.GRACy_main.py (built into GRACy.py by install.sh) placed its six module buttons and the logo at
fixed pixels with fixed-size icons, so on a high-DPI display it was as small as the modules. Its
layout now comes from launcher.layout(factor), the factor from src/scripts/utils/uiscale.py. At 1 it
is the layout GRACy always had.
"""

import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
LAUNCHER_SRC = os.path.join(REPO, "src", ".GRACy_main.py")

import launcher  # noqa: E402

# GRACy's launcher as designed (factor 1): module, icon, x, y, icon size.
DESIGNED_TILES = [
    ("readsFiltering", "filtering.jpg", 30, 30, 200),
    ("genotyping", "Classification.jpg", 280, 30, 200),
    ("assembly", "Assembly.jpg", 530, 30, 200),
    ("annotation", "Annotation.jpg", 780, 30, 200),
    ("snpCalling", "SNPcalling.jpg", 30, 280, 200),
    ("dbsubmission", "DB.jpg", 280, 280, 200),
]


class Layout(unittest.TestCase):

    def test_at_1_it_is_the_designed_layout(self):
        layout = launcher.layout(1.0)
        self.assertEqual(layout["window"], (1000, 700))
        self.assertEqual(layout["tiles"], DESIGNED_TILES)
        self.assertEqual(layout["logo"], ("IconGRACy.jpg", 820, 520, 150))

    def test_window_positions_and_icons_scale_with_the_factor(self):
        layout = launcher.layout(1.5)
        self.assertEqual(layout["window"], (1500, 1050))
        self.assertEqual(layout["tiles"], [(m, icon, x * 1.5, y * 1.5, size * 1.5)
                                           for m, icon, x, y, size in DESIGNED_TILES])
        self.assertEqual(layout["logo"], ("IconGRACy.jpg", 1230, 780, 225))

    def test_sizes_are_whole_pixels(self):
        layout = launcher.layout(1.25)
        self.assertEqual(layout["window"], (1250, 875))
        self.assertEqual(layout["tiles"][1], ("genotyping", "Classification.jpg", 350, 38, 250))
        for value in layout["window"] + layout["tiles"][1][2:] + layout["logo"][1:]:
            self.assertIsInstance(value, int)


class EveryModuleHasAButton(unittest.TestCase):

    def test_one_tile_per_module(self):
        self.assertEqual(sorted(t[0] for t in launcher.layout(1.0)["tiles"]), sorted(launcher.MODULES))


class LauncherSource(unittest.TestCase):
    """GRACy.py is a Tk window (it needs a display), so its use of the layout is checked in source."""

    def setUp(self):
        with open(LAUNCHER_SRC) as fh:
            self.src = "\n".join(l for l in fh.read().splitlines() if not l.lstrip().startswith("#"))

    def test_the_launcher_is_laid_out_from_the_scaled_layout(self):
        self.assertIn("uiscale.scale_factor(os.environ, uiscale.read_xft_dpi)", self.src)
        self.assertIn("layout(factor)", self.src)
        self.assertNotRegex(self.src, r"place\(x=\d")              # no fixed pixel positions left
        self.assertNotRegex(self.src, r"\bw=1000|\bh=700")

    def test_icons_are_resized_to_the_scaled_size(self):
        self.assertIn(".resize((size, size)", self.src)

    def test_tk_text_scales_with_the_factor(self):
        """Tk sizes fonts in points: 96 dpi is 96/72 pixels per point, times the factor."""
        self.assertIn('tk.call("tk", "scaling", factor * 96.0 / 72.0)', self.src)

    def test_each_tile_launches_its_module(self):
        self.assertIn("for module, icon, x, y, size in", self.src)
        self.assertIn("command=lambda module=module: launch(module)", self.src)


class Icons(unittest.TestCase):

    def test_every_icon_exists(self):
        layout = launcher.layout(1.0)
        for icon in [t[1] for t in layout["tiles"]] + [layout["logo"][0]]:
            self.assertTrue(os.path.isfile(os.path.join(REPO, "src", "GUI", "IconsFinal", icon)), icon)


if __name__ == "__main__":
    unittest.main()
