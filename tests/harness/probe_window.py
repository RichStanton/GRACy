"""Open a GRACy module's window through its real entry point and report how it was drawn (#108).

Usage: probe_window.py <module script> <installation directory>

Runs the module as __main__, exactly as the launcher starts it, but replaces QApplication.exec_()
so that, once the window is shown, this prints one JSON line and exits instead of waiting for the
user:
    {"scale": <device pixel ratio Qt applied>, "font_dpi": <logical DPI text is drawn at>,
     "qt_font_dpi": <QT_FONT_DPI the module started Qt with, or null>,
     "clipped": [[widget, text, width its text needs, width it has], ...],
     "ctrl_c_ends_it": <true when Ctrl-C (SIGINT) has its default action, ending the process (#126)>}
A label's or button's text is "clipped" when it is wider than the widget (the #108 symptom).
Run it with QT_QPA_PLATFORM=offscreen. The offscreen platform draws text at 100 dpi whatever
QT_FONT_DPI says (only the X platform reads it), so qt_font_dpi reports what the module asked for.
"""

import json
import os
import runpy
import signal
import sys

from PyQt5 import QtWidgets

TEXT_WIDGETS = (QtWidgets.QLabel, QtWidgets.QPushButton, QtWidgets.QRadioButton, QtWidgets.QCheckBox)


def clipped(window):
    found = []
    for widget in window.findChildren(TEXT_WIDGETS):
        if not widget.text() or not widget.isVisible():
            continue
        needs = widget.sizeHint().width()
        if needs > widget.width():
            found.append([widget.objectName(), widget.text(), needs, widget.width()])
    return found


def report(app):
    windows = [w for w in app.topLevelWidgets() if w.isVisible()]
    screen = app.primaryScreen()
    print(json.dumps({"scale": screen.devicePixelRatio(),
                      "font_dpi": screen.logicalDotsPerInch(),
                      "qt_font_dpi": os.environ.get("QT_FONT_DPI"),
                      "clipped": [c for w in windows for c in clipped(w)],
                      "ctrl_c_ends_it": signal.getsignal(signal.SIGINT) == signal.SIG_DFL}))
    return 0


def exec_instead(self):
    self.processEvents()
    return report(self)


if __name__ == "__main__":
    script, installation_directory = sys.argv[1], sys.argv[2]
    QtWidgets.QApplication.exec_ = exec_instead
    sys.argv = [script, installation_directory]
    runpy.run_path(script, run_name="__main__")
