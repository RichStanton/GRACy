"""Every module window scales as a whole on high-DPI displays, and its text fits (#108).

Each module window places its widgets at fixed pixels. Before #108, raising Linux's display
scaling grew only the text, so it was cut off. Now each module sets Qt's scaling from
src/scripts/utils/uiscale.py before it creates its QApplication. Each module is opened here through
its real entry point (tests/harness/probe_window.py), offscreen, at 1x, 1.5x and 2x (GRACY_SCALE),
and checked: Qt applied the factor, the module started Qt with text at 96 dpi (so the desktop's
font DPI doesn't scale text a second time; the offscreen platform itself always draws at 100 dpi,
slightly larger, which makes the text-fits check a little stricter), and no label's or button's
text is wider than its widget.
"""

import json
import os
import subprocess
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBE = os.path.join(REPO, "tests", "harness", "probe_window.py")
INSTALL = REPO + "/"

try:
    import PyQt5  # noqa: F401
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

MODULES = ["assembly/assemblyQt.py", "readsFiltering/readsFilteringQt.py", "genotyping/genotypingQt.py",
           "annotation/annotationQt.py", "snpCalling/snpCallingQt.py", "dbsubmission/dbsubmissionQt.py"]
FACTORS = (1.0, 1.5, 2.0)


def open_window(script, **env):
    environ = dict(os.environ, QT_QPA_PLATFORM="offscreen", **env)
    for name in ("QT_SCALE_FACTOR", "QT_FONT_DPI"):
        if name not in env:
            environ.pop(name, None)
    out = subprocess.run([sys.executable, PROBE, os.path.join(REPO, "src", "scripts", script), INSTALL],
                         env=environ, cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         universal_newlines=True, timeout=120)
    lines = [l for l in out.stdout.splitlines() if l.startswith("{")]
    if out.returncode != 0 or not lines:
        raise AssertionError("%s didn't open (exit %d):\n%s" % (script, out.returncode, out.stderr[-2000:]))
    return json.loads(lines[-1])


@unittest.skipUnless(HAVE_QT, "needs PyQt5 (the app env, src/condaApp)")
class ModuleWindowsScale(unittest.TestCase):

    def test_each_window_scales_by_gracy_scale_and_its_text_fits(self):
        for script in MODULES:
            for factor in FACTORS:
                with self.subTest(module=script, factor=factor):
                    drawn = open_window(script, GRACY_SCALE=str(factor))
                    self.assertEqual(drawn["scale"], factor)
                    self.assertEqual(drawn["qt_font_dpi"], "96")
                    self.assertEqual(drawn["clipped"], [])


if __name__ == "__main__":
    unittest.main()
