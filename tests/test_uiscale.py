"""GUI scale factor for high-DPI displays (src/scripts/utils/uiscale.py), #108.

GRACy's windows place every widget at fixed pixels. Raising Linux's display scaling raises the
desktop's font DPI (Xft.dpi), which Qt follows for text only, so text outgrows its boxes. The helper
picks one factor (GRACY_SCALE, else the user's own QT_SCALE_FACTOR, else Xft.dpi / 96, else 1) and
sets Qt to scale everything by it, with the font DPI held at 96 so text isn't scaled twice. The
desktop's Xft.dpi is passed in here, so the tests don't depend on the machine's display.
"""

import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import uiscale  # noqa: E402


def desktop(dpi):
    """A stand-in for reading the desktop's Xft.dpi (None: no X resource)."""
    return lambda: dpi


class ScaleFactor(unittest.TestCase):

    def test_the_desktop_font_dpi_sets_the_factor(self):
        for dpi, factor in ((96, 1.0), (120, 1.25), (144, 1.5), (192, 2.0)):
            with self.subTest(dpi=dpi):
                self.assertEqual(uiscale.scale_factor({}, desktop(dpi)), factor)

    def test_no_desktop_font_dpi_gives_1(self):
        self.assertEqual(uiscale.scale_factor({}, desktop(None)), 1.0)

    def test_a_desktop_font_dpi_below_96_gives_1_not_a_smaller_window(self):
        """Some setups (often VMs) report 72; GRACy isn't shrunk below its designed size."""
        self.assertEqual(uiscale.scale_factor({}, desktop(72)), 1.0)

    def test_gracy_scale_overrides_the_desktop(self):
        """The user's override, e.g. a high-DPI panel left at 100% scaling (decided on #108)."""
        self.assertEqual(uiscale.scale_factor({"GRACY_SCALE": "1.75"}, desktop(144)), 1.75)
        self.assertEqual(uiscale.scale_factor({"GRACY_SCALE": "0.8"}, desktop(96)), 0.8)

    def test_a_gracy_scale_that_isnt_a_positive_number_is_ignored_with_a_warning(self):
        for bad in ("", "big", "0", "-1.5", "nan", "inf"):
            with self.subTest(GRACY_SCALE=bad):
                with self.assertWarnsRegex(UserWarning, "GRACY_SCALE=%r is not a positive number" % bad):
                    self.assertEqual(uiscale.scale_factor({"GRACY_SCALE": bad}, desktop(144)), 1.5)

    def test_a_qt_scale_factor_the_user_set_is_respected(self):
        self.assertEqual(uiscale.scale_factor({"QT_SCALE_FACTOR": "1.25"}, desktop(192)), 1.25)

    def test_gracy_scale_wins_over_a_qt_scale_factor(self):
        env = {"GRACY_SCALE": "2", "QT_SCALE_FACTOR": "1.25"}
        self.assertEqual(uiscale.scale_factor(env, desktop(96)), 2.0)


class ApplyQtScaling(unittest.TestCase):
    """What a module sets in its environment before it creates its QApplication."""

    def test_qt_scales_everything_by_the_factor_with_text_held_at_96_dpi(self):
        env = {}
        self.assertEqual(uiscale.apply_qt_scaling(env, desktop(144)), 1.5)
        self.assertEqual(env, {"QT_SCALE_FACTOR": "1.5", "QT_FONT_DPI": "96"})

    def test_a_font_dpi_the_user_set_is_left_alone(self):
        env = {"QT_FONT_DPI": "110"}
        uiscale.apply_qt_scaling(env, desktop(144))
        self.assertEqual(env, {"QT_SCALE_FACTOR": "1.5", "QT_FONT_DPI": "110"})


class DesktopFontDpi(unittest.TestCase):
    """Xft.dpi comes from the X server's resource database (what `xrdb -query` prints)."""

    def test_xft_dpi_is_read_from_the_resource_string(self):
        resources = "Xcursor.size:\t24\nXft.antialias:\t1\nXft.dpi:\t144\nXft.hinting:\t1\n"
        self.assertEqual(uiscale.parse_xft_dpi(resources), 144.0)

    def test_a_missing_or_unreadable_xft_dpi_gives_none(self):
        for resources in (None, "", "Xcursor.size:\t24\n", "Xft.dpi:\tbig\n", "Xft.dpi:\t0\n"):
            with self.subTest(resources=resources):
                self.assertIsNone(uiscale.parse_xft_dpi(resources))

    def test_no_x_display_gives_none(self):
        self.assertIsNone(uiscale.read_xft_dpi(display=":4242"))


if __name__ == "__main__":
    unittest.main()
