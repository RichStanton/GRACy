"""Run a batch off a module window's GUI thread (#126), so the window repaints and answers while it runs.

Built for the assembly window and reused by the other modules' windows (#138-#142). A `Batch` runs
`job(log, on_sample)`, a headless pipeline call, on a QThread. What the job reports arrives as signals
on the GUI thread, where the window may touch its widgets:

    line(str)          a log line
    sample(object)     the job started this sample (whatever it passed to on_sample)
    finished(object)   the job's return value
    crashed(str, str)  the job raised: the error, and its traceback

There's no Cancel: a sample's external tools can't be stopped cleanly (decisions on #126).
"""

import traceback

from PyQt5 import QtCore
from PyQt5.QtWidgets import QMessageBox


class _Worker(QtCore.QObject):
    line = QtCore.pyqtSignal(str)
    sample = QtCore.pyqtSignal(object)
    finished = QtCore.pyqtSignal(object)
    crashed = QtCore.pyqtSignal(str, str)

    def __init__(self, job):
        super().__init__()
        self._job = job

    @QtCore.pyqtSlot()
    def run(self):
        try:
            results = self._job(log=self.line.emit, on_sample=self.sample.emit)
        except Exception as exc:   # a pipeline bug: the window says so instead of hanging (#126)
            self.crashed.emit("%s: %s" % (type(exc).__name__, exc), traceback.format_exc())
        else:
            self.finished.emit(results)


class Batch(QtCore.QObject):
    """One run of `job` on its own thread. Create it on the GUI thread; keep a reference while it runs."""

    line = QtCore.pyqtSignal(str)
    sample = QtCore.pyqtSignal(object)
    finished = QtCore.pyqtSignal(object)
    crashed = QtCore.pyqtSignal(str, str)

    def __init__(self, job, parent=None):
        super().__init__(parent)
        self.running = False
        self._thread = QtCore.QThread()
        self._worker = _Worker(job)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        # Signals from the worker's thread are queued to this object's (the GUI) thread.
        self._worker.line.connect(self.line)
        self._worker.sample.connect(self.sample)
        self._worker.finished.connect(self._finish)
        self._worker.crashed.connect(self._crash)

    def start(self):
        self.running = True
        self._thread.start()

    def _stop_thread(self):
        self._thread.quit()
        self._thread.wait()
        self.running = False

    @QtCore.pyqtSlot(object)
    def _finish(self, results):
        self._stop_thread()
        self.finished.emit(results)

    @QtCore.pyqtSlot(str, str)
    def _crash(self, error, trace):
        self._stop_thread()
        self.crashed.emit(error, trace)


CLOSE_REFUSED = ("A batch is running. The window can be closed when it finishes.\n\n"
                 "To stop the batch now, press Ctrl-C in the terminal GRACy was started from (or, if it "
                 "was started from a desktop icon, end it from the system monitor).")


class _CloseGuard(QtCore.QObject):
    def __init__(self, widget, running, message):
        super().__init__(widget)
        self._running = running
        self._message = message

    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.Close and self._running():
            event.ignore()
            msg = QMessageBox()
            msg.setIcon(QMessageBox.Information)
            msg.setWindowTitle("Batch running")
            msg.setText(self._message)
            msg.setStandardButtons(QMessageBox.Ok)
            msg.exec_()
            return True
        return False


def guard_close(widget, running, message=CLOSE_REFUSED):
    """Refuse to close `widget` while `running()` is true, and say how to stop the batch instead (#126).
    Closing mid-batch would leave its thread running with no window; the guard is owned by `widget`.
    `message` is what the refusal says: a module can add to CLOSE_REFUSED what stopping means for it (#142)."""
    guard = _CloseGuard(widget, running, message)
    widget.installEventFilter(guard)
    return guard


def report_crash(log, what, error, trace):
    """Tell the user a batch stopped on a bug (#126): `error` and `trace` go through `log` (the window's
    log and the terminal), and a dialog says so. `what` names the module, e.g. "Assembly"."""
    log("\n%s stopped: %s\n%s" % (what, error, trace))
    msg = QMessageBox()
    msg.setIcon(QMessageBox.Critical)
    msg.setWindowTitle("%s stopped" % what)
    msg.setText("%s stopped unexpectedly. Samples that had finished keep their results; see the log for "
                "details." % what)
    msg.setStandardButtons(QMessageBox.Ok)
    msg.exec_()
