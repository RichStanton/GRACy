"""Capture the manual's screenshots of GRACy's windows, with no display (#266, ADR-0009).

    src/condaApp/bin/python docs/manual/screenshots.py [--quick] [--out DIR]

Writes to docs/manual/img by default. Each module window is opened with Qt's offscreen platform, filled
in as its chapter's walkthrough does, and saved as a PNG. Re-run this when a window changes rather than
taking screenshots by hand. The images use Qt's default style and fonts, not a desktop theme.

The launcher is Tkinter, which needs an X display: the real launcher runs on a private Xvfb and is
grabbed from it (#267). Without Xvfb (`sudo apt install xvfb`) that image is left as it is, with a
message. The images in BATCH_IMAGES need a real batch (about half a minute); --quick leaves them out.

A chapter adds its windows to CAPTURES: a file name and a function that builds the window from the
install folder and fills it in. --list names every image.
"""

import argparse
import importlib
import os
import shutil
import subprocess
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
INSTALL = REPO + "/"   # GRACy's windows take the install folder with a trailing slash

from PyQt5 import QtCore, QtWidgets  # noqa: E402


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
LAUNCHER_IMAGE = "launcher.png"
BATCH_IMAGES = ("batch-running.png", "batch-summary.png")   # chapter 3: during a batch, and its summary
BATCH_FOLDER = "/tmp/gracy-manual"   # shown in the images, so a fixed path: they change only if GRACy does


def save(widget, out, name):
    if not widget.grab().save(os.path.join(out, name)):
        raise SystemExit("Could not save " + name)
    print(os.path.join(out, name))


def capture_windows(app, out):
    for name, build in CAPTURES.items():
        window = build(INSTALL)
        window.show()
        app.processEvents()
        save(window, out, name)
        window.close()


def capture_launcher(out):
    """Run the real launcher on a private Xvfb the size of its window, and grab it once it is drawn."""
    xvfb = shutil.which("Xvfb")
    if xvfb is None:
        sys.stderr.write("%s not captured: the launcher needs Xvfb (sudo apt install xvfb)\n" % LAUNCHER_IMAGE)
        return
    from PIL import ImageGrab
    sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
    import launcher
    # The launcher centres itself on its screen, so on a screen of its own size it fills it exactly.
    # Only the abstract socket ("-nolisten unix"): under WSL /tmp/.X11-unix is read-only, and Xvfb stops
    # if it can't make a socket file there.
    with tempfile.TemporaryFile() as errors:
        server = subprocess.Popen([xvfb, "-displayfd", "1", "-nolisten", "tcp", "-nolisten", "unix", "-screen", "0",
                                   "%dx%dx24" % launcher.WINDOW], stdout=subprocess.PIPE, stderr=errors)
        gracy = None
        try:
            number = server.stdout.readline().decode().strip()   # written when the server is ready
            if not number:
                errors.seek(0)
                raise SystemExit("Xvfb didn't start:\n" + errors.read(2000).decode("utf-8", "replace"))
            display = ":" + number
            # GRACy.py as install.sh writes it: the install folder, then src/.GRACy_main.py.
            with open(os.path.join(REPO, "src", ".GRACy_main.py")) as fh:
                source = "installationDirectory = %r\n%s" % (INSTALL, fh.read())
            gracy = subprocess.Popen([sys.executable, "-c", source],
                                     env=dict(os.environ, DISPLAY=display, GRACY_SCALE="1"))
            image = drawn(lambda: ImageGrab.grab(xdisplay=display).convert("RGB"), gracy)
            image.save(os.path.join(out, LAUNCHER_IMAGE))
            print(os.path.join(out, LAUNCHER_IMAGE))
        finally:
            for process in (gracy, server):
                if process is not None:
                    process.terminate()
                    process.wait()
            server.stdout.close()


def drawn(grab, process, timeout=30):
    """The screen once it shows something and has stopped changing."""
    last, same, deadline = None, 0, time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise SystemExit("The launcher stopped (exit %s) before it was drawn" % process.returncode)
        image = grab()
        same = same + 1 if last is not None and image.tobytes() == last.tobytes() else 0
        if same >= 3 and image.getcolors(256) is None:   # more than 256 colours: the icons are there
            return image
        last = image
        time.sleep(0.2)
    raise SystemExit("The launcher wasn't drawn within %d s" % timeout)


def batch_samples(folder):
    """Three samples a batch ends differently for: testDataset's merlin (completes), a mix of two strains
    (completes with a warning) and merlin with its read 1 cut short (fails the input check)."""
    sys.path.insert(0, os.path.join(REPO, "tests", "harness"))
    import smoke_genotyping
    reads = os.path.join(REPO, "testDataset", "reads", "merlin_%d.fastq")
    mixed = smoke_genotyping.write_mixed_sample(os.path.join(folder, "mixed"))
    paths = []
    for mate in (1, 2):
        for sample, source in (("sample1", reads % mate), ("sample2", str(mixed[mate - 1])),
                               ("sample3", reads % mate)):
            paths.append(os.path.join(folder, "%s_%d.fastq" % (sample, mate)))
            shutil.copyfile(source, paths[-1])
    cut = os.path.join(folder, "sample3_1.fastq")
    os.truncate(cut, os.path.getsize(cut) // 2)
    return sorted(paths)


def capture_batch(app, out):
    """Genotype three samples through the window, as a user would: the window while the second sample
    runs, and the summary when the batch ends."""
    try:
        os.mkdir(BATCH_FOLDER)
    except FileExistsError:
        raise SystemExit("%s already exists: remove it first (the batch's files go there)" % BATCH_FOLDER)
    try:
        reads, results = os.path.join(BATCH_FOLDER, "reads"), os.path.join(BATCH_FOLDER, "results")
        os.mkdir(reads)
        os.mkdir(results)
        files = batch_samples(reads)
        window = module_window("genotyping", "genotypingQt")(INSTALL)
        ui = window._ui
        choose = QtWidgets.QFileDialog.getOpenFileNames
        QtWidgets.QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: (files, ""))
        try:
            ui.selectFiles()
        finally:
            QtWidgets.QFileDialog.getOpenFileNames = choose
        ui.outputFolderEntry.setText(results)
        window.show()
        started = []

        def sample_started(_pair):
            started.append(_pair)
            if len(started) == 2:   # the next turn of the event loop: the window has caught up
                QtCore.QTimer.singleShot(1000, lambda: save(window, out, BATCH_IMAGES[0]))

        def look_for_the_summary():
            dialog = app.activeModalWidget()
            if dialog is None:
                return
            poll.stop()
            save(dialog, out, BATCH_IMAGES[1])
            dialog.done(0)
            app.quit()

        poll = QtCore.QTimer()
        poll.timeout.connect(look_for_the_summary)
        poll.start(500)
        ui.genotypeButton.click()
        if ui.batch is not None:
            ui.batch.sample.connect(sample_started)
        app.exec_()
        window.close()
    finally:
        shutil.rmtree(BATCH_FOLDER, ignore_errors=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=os.path.join(HERE, "img"), help="folder for the PNGs")
    parser.add_argument("--quick", action="store_true", help="leave out the images that need a real batch")
    parser.add_argument("--list", action="store_true", help="name every image and stop")
    args = parser.parse_args(argv)
    if args.list:
        print("\n".join(list(CAPTURES) + [LAUNCHER_IMAGE] + list(BATCH_IMAGES)))
        return
    os.makedirs(args.out, exist_ok=True)
    app = QtWidgets.QApplication(["screenshots"])
    capture_windows(app, args.out)
    capture_launcher(args.out)
    if not args.quick:
        capture_batch(app, args.out)


if __name__ == "__main__":
    main()
