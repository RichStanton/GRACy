"""Capture the manual's screenshots of GRACy's windows, with no display (#266, ADR-0009).

    src/condaApp/bin/python docs/manual/screenshots.py [--out DIR]     default: docs/manual/img

Each window is opened with Qt's offscreen platform, filled in as its chapter's walkthrough does, and
saved as a PNG. Re-run this when a window changes rather than taking screenshots by hand. The images
use Qt's default style and fonts, not a desktop theme.

A chapter adds its windows to CAPTURES: a file name and a function that builds the window from the
install folder and fills it in. The launcher is Tkinter, which can't be captured offscreen; it isn't
captured here (#267).
"""

import argparse
import importlib
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
INSTALL = REPO + "/"   # GRACy's windows take the install folder with a trailing slash

from PyQt5 import QtWidgets  # noqa: E402


def module_window(folder, module):
    """build(install) -> the module's window, as its own __main__ builds it."""
    def build(install):
        sys.path.insert(0, os.path.join(install, "src", "scripts", folder))
        ui_module = importlib.import_module(module)
        form = QtWidgets.QWidget()
        ui = ui_module.Ui_Form()
        ui.setupUi(form, install)
        form._ui = ui   # keep the Ui object alive with its window
        return form
    return build


# File name -> how to build and fill in the window it shows.
CAPTURES = {
    "readsfiltering-window.png": module_window("readsFiltering", "readsFilteringQt"),
}


def capture(out):
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["screenshots"])
    os.makedirs(out, exist_ok=True)
    for name, build in CAPTURES.items():
        window = build(INSTALL)
        window.show()
        app.processEvents()
        if not window.grab().save(os.path.join(out, name)):
            raise SystemExit("Could not save " + name)
        window.close()
        print(os.path.join(out, name))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=os.path.join(HERE, "img"), help="folder for the PNGs")
    capture(parser.parse_args(argv).out)


if __name__ == "__main__":
    main()
