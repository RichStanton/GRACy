"""`utils/qtbatch.py`'s close guard (#126), and the optional message ENA submission needs (#142).

The rest of qtbatch (the worker, the crash report) is tested through each module's window tests.
Needs PyQt5 (the app env, src/condaApp); skipped where it isn't installed.
"""

import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import qtbatch
    from PyQt5 import QtWidgets
    _IMPORT_ERR = None
except Exception as exc:  # PyQt5 absent outside the app env (src/condaApp)
    qtbatch, _IMPORT_ERR = None, exc


@unittest.skipUnless(qtbatch is not None, "qtbatch not importable: %s" % _IMPORT_ERR)
class GuardClose(unittest.TestCase):

    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.shown = []

        def record(box):
            self.shown.append((box.icon(), box.windowTitle(), box.text()))
            return 0
        exec_ = qtbatch.QMessageBox.exec_
        qtbatch.QMessageBox.exec_ = record
        self.addCleanup(setattr, qtbatch.QMessageBox, "exec_", exec_)
        self.form = QtWidgets.QWidget()
        self.form.show()
        self.running = True

    def test_the_default_message_is_close_refused(self):
        qtbatch.guard_close(self.form, lambda: self.running)
        self.assertFalse(self.form.close())
        self.assertEqual(self.shown, [(qtbatch.QMessageBox.Information, "Batch running", qtbatch.CLOSE_REFUSED)])

    def test_a_window_can_give_its_own_message(self):
        qtbatch.guard_close(self.form, lambda: self.running, message="Wait for it.")
        self.assertFalse(self.form.close())
        self.assertEqual([text for _, _, text in self.shown], ["Wait for it."])

    def test_it_closes_once_the_batch_is_not_running(self):
        qtbatch.guard_close(self.form, lambda: self.running, message="Wait for it.")
        self.running = False
        self.assertTrue(self.form.close())
        self.assertEqual(self.shown, [])


if __name__ == "__main__":
    unittest.main()
