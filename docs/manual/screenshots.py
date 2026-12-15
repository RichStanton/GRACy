"""Capture the manual's screenshots of GRACy's windows, with no display (#266, ADR-0009).

    src/condaApp/bin/python docs/manual/screenshots.py [--quick] [--out DIR]

Writes to docs/manual/img by default. Each module window is opened with Qt's offscreen platform, filled
in as its chapter's walkthrough does, and saved as a PNG. Re-run this when a window changes rather than
taking screenshots by hand. The images use Qt's default style and fonts, not a desktop theme.

The launcher is Tkinter, which needs an X display: the real launcher runs on a private Xvfb and is
grabbed from it (#267). Without Xvfb (`sudo apt install xvfb`) that image is left as it is, with a
message. The images in BATCH_IMAGES need real batches (about two minutes); --quick leaves them out.

A chapter adds its windows to CAPTURES: a file name and a function that builds the window from the
install folder and fills it in. --list names every image.
"""

import argparse
import contextlib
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


def choose_files(ui, files):
    """Select `files` in the window, as a user does in its file dialog."""
    choose = QtWidgets.QFileDialog.getOpenFileNames
    QtWidgets.QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: (files, ""))
    try:
        ui.selectFiles()
    finally:
        QtWidgets.QFileDialog.getOpenFileNames = choose


def test_dataset():
    reads = os.path.join(REPO, "testDataset", "reads")
    return sorted(os.path.join(reads, name) for name in os.listdir(reads))


def readsfiltering_walkthrough(install, results="/home/ana/hcmv/filtered"):
    """The reads filtering window filled in as chapter 4's walkthrough does."""
    window = module_window("readsFiltering", "readsFilteringQt")(install)
    ui = window._ui
    choose_files(ui, test_dataset())
    ui.outputFolderEntry.setText(results)
    ui.numThreadsCombo.setCurrentText("4")
    for box in (ui.adaptersTrimmingCheckbox, ui.readsDeduplicationCheckbox, ui.merlinReferenceAlignmentCheckbox):
        box.setChecked(True)
    return window


def genotyping_walkthrough(install, results="/home/ana/hcmv/genotypes"):
    """The genotyping window filled in as chapter 5's walkthrough does: every setting left as it is."""
    window = module_window("genotyping", "genotypingQt")(install)
    choose_files(window._ui, test_dataset())
    window._ui.outputFolderEntry.setText(results)
    return window


ASSEMBLY_FOLDER = "/home/ana/hcmv/assembly"   # chapter 6's batch folder, as its images show it


def assembly_walkthrough(install):
    """The assembly window as chapter 6's walkthrough has it before Run: the confs its dialog made, and
    the run settings."""
    window = module_window("assembly", "assemblyQt")(install)
    ui = window._ui
    confs = [os.path.join(ASSEMBLY_FOLDER, sample + ".conf") for sample in ("merlinVar", "merlin")]   # its order
    for conf in confs:
        ui.selectedFilesArea.append(os.path.basename(conf))
    ui.showLine("\nCreated 2 configuration files in %s:\n%s" % (ASSEMBLY_FOLDER, "\n".join(confs)))
    ui.showLine("All 2 configuration files pass the check.")
    ui.numThreadsCombo.setCurrentText("8")
    ui.memoryCombo.setCurrentText("8")
    return window


def annotation_walkthrough(install):
    """The annotation window filled in as chapter 7's walkthrough does, with the genomes chapter 6's
    walkthrough makes."""
    window = module_window("annotation", "annotationQt")(install)
    choose_files(window._ui, ["/home/ana/hcmv/assembly/%s_genome.fasta" % s for s in ("merlin", "merlinVar")])
    window._ui.outputFolderEntry.setText("/home/ana/hcmv/annotation")
    return window


def snpcalling_walkthrough(install):
    """The SNP calling window filled in as chapter 8's walkthrough does, with the files chapters 4, 6 and
    7's walkthroughs make."""
    window = module_window("snpCalling", "snpCallingQt")(install)
    ui = window._ui
    choose_files(ui, ["/home/ana/hcmv/filtered/%s_tr_%d.fastq" % (s, m) for s in ("merlin", "merlinVar") for m in (1, 2)])
    ui.cdsFileEntry.setText("/home/ana/hcmv/annotation/merlin_genome.fasta_cds.fasta")
    ui.annotationFileEntry.setText("/home/ana/hcmv/annotation/merlin_genome.fasta_annotation.gff")
    ui.genomeFileEntry.setText("/home/ana/hcmv/assembly/merlin_genome.fasta")
    ui.outputFolderEntry.setText("/home/ana/hcmv/snps")
    ui.numThreadsCombo.setCurrentText("4")
    return window


def create_samples_walkthrough(install):
    """The "Create samples from reads" dialog as chapter 6's walkthrough fills it in, with the files
    chapter 4's walkthrough makes (empty ones here: the dialog goes by their names)."""
    module_window("assembly", "assemblyQt")(install)   # puts assemblyQt on the path
    import assemblyQt
    dialog = assemblyQt.CreateSamplesDialog()
    with tempfile.TemporaryDirectory() as folder:
        for sample in ("merlin", "merlinVar"):
            for end in ("_tr_1", "_tr_2", "_tr_dd_1", "_tr_dd_2"):
                open(os.path.join(folder, sample + end + ".fastq"), "w").close()
        dialog.setAssemblyReads(sorted(os.path.join(folder, f) for f in os.listdir(folder) if "_dd_" in f))
        dialog.outputEntry.setText(ASSEMBLY_FOLDER)
    dialog.templateEntry.blockSignals(True)   # show the manual's install folder, not this one
    dialog.templateEntry.setText("/home/ana/GRACy/src/scripts/assembly/assembly.conf")
    dialog.resize(960, 560)
    return dialog


def dbsubmission_walkthrough(install):
    """The ENA submission window filled in as chapter 9's walkthrough does: a test submission of both test
    samples, with a new project and new samples (the window's own choices). The password shows as dots."""
    window = module_window("dbsubmission", "dbsubmissionQt")(install)
    ui = window._ui
    choose_files(ui, ["/home/ana/hcmv/ena-reads/%s_%d.fastq.gz" % (s, m) for s in ("merlin", "merlinVar") for m in (1, 2)])
    tables = "/home/ana/hcmv/ena-tables/"
    ui.projectInfoEntry.setText(tables + "project.txt")
    ui.sampleInfoEntry.setText(tables + "samples.txt")
    ui.readsInfoEntry.setText(tables + "reads.txt")
    ui.usernameEntry.setText("Webin-12345")
    ui.passwordEntry.setText("not-a-password")
    ui.outputFolderEntry.setText("/home/ana/hcmv/ena-submission")
    return window


# File name -> how to build and fill in the window it shows.
CAPTURES = {
    "readsfiltering-window.png": readsfiltering_walkthrough,
    "genotyping-window.png": genotyping_walkthrough,
    "assembly-create-samples.png": create_samples_walkthrough,
    "assembly-window.png": assembly_walkthrough,
    "annotation-window.png": annotation_walkthrough,
    "snpcalling-window.png": snpcalling_walkthrough,
    "dbsubmission-window.png": dbsubmission_walkthrough,
}
LAUNCHER_IMAGE = "launcher.png"
BATCH_IMAGES = ("batch-running.png", "batch-summary.png",   # chapter 3: during a batch, and its summary
                "readsfiltering-coverage.png",              # chapter 4: a plot its walkthrough makes
                "genotyping-plot.png",                      # chapter 5: the plot its walkthrough makes
                "genotyping-plot-mixed.png")                # chapter 5: chapter 3's samples 1 and 2 (mixed)
BATCH_FOLDER = "/tmp/gracy-manual"   # shown in the images, so a fixed path: they change only if GRACy does


def save(shown, out, name):
    """Save a window, or a picture already taken of one, as out/name."""
    image = shown.grab() if isinstance(shown, QtWidgets.QWidget) else shown
    if not image.save(os.path.join(out, name)):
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


@contextlib.contextmanager
def batch_folder():
    """BATCH_FOLDER/reads and BATCH_FOLDER/results for one batch, removed afterwards."""
    try:
        os.mkdir(BATCH_FOLDER)
    except FileExistsError:
        raise SystemExit("%s already exists: remove it first (the batch's files go there)" % BATCH_FOLDER)
    try:
        folders = os.path.join(BATCH_FOLDER, "reads"), os.path.join(BATCH_FOLDER, "results")
        for folder in folders:
            os.mkdir(folder)
        yield folders
    finally:
        shutil.rmtree(BATCH_FOLDER, ignore_errors=True)


def run_batch(app, ui, button, on_sample=lambda pair: None):
    """Press `button` and wait for the batch to end. Returns its summary dialog's text and image."""
    dialogs = []

    def look_for_the_summary():
        dialog = app.activeModalWidget()
        if dialog is not None:
            poll.stop()
            dialogs.append((dialog.text(), dialog.grab()))
            dialog.done(0)
            app.quit()

    poll = QtCore.QTimer()
    poll.timeout.connect(look_for_the_summary)
    poll.start(500)
    button.click()
    if ui.batch is not None:
        ui.batch.sample.connect(on_sample)
    app.exec_()
    return dialogs[0]


def plot_genotypes(ui, results, samples, out, name):
    """Press Plot for the samples' ID cards, as a user does, and save the plot at a page's width (GRACy
    draws it 6000 pixels wide)."""
    from PIL import Image
    cards = [os.path.join(results, sample + "_1_IDCard.txt") for sample in samples]
    choose, ask = QtWidgets.QFileDialog.getOpenFileNames, QtWidgets.QInputDialog.getText
    QtWidgets.QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: (cards, ""))
    QtWidgets.QInputDialog.getText = staticmethod(lambda *a, **k: ("strains", True))
    try:
        ui.plotButton.click()
    finally:
        QtWidgets.QFileDialog.getOpenFileNames, QtWidgets.QInputDialog.getText = choose, ask
    with Image.open(os.path.join(results, "strains.png")) as image:
        image.resize((1800, 900), Image.LANCZOS).save(os.path.join(out, name))
    print(os.path.join(out, name))


def capture_genotyping_batch(app, out):
    """Genotype three samples through the window, as a user would: the window while the second sample
    runs, and the summary when the batch ends."""
    with batch_folder() as (reads, results):
        files = batch_samples(reads)
        window = module_window("genotyping", "genotypingQt")(INSTALL)
        ui = window._ui
        choose_files(ui, files)
        ui.outputFolderEntry.setText(results)
        window.show()
        started = []

        def sample_started(_pair):
            started.append(_pair)
            if len(started) == 2:   # the next turn of the event loop: the window has caught up
                QtCore.QTimer.singleShot(1000, lambda: save(window, out, BATCH_IMAGES[0]))

        _, image = run_batch(app, ui, ui.genotypeButton, sample_started)
        save(image, out, BATCH_IMAGES[1])
        plot_genotypes(ui, results, ("sample1", "sample2"), out, BATCH_IMAGES[4])
        window.close()


def capture_genotyping_walkthrough(app, out):
    """Chapter 5's walkthrough, run through the window: the plot of its two ID cards."""
    with batch_folder() as (_, results):
        window = genotyping_walkthrough(INSTALL, results)
        window.show()
        run_batch(app, window._ui, window._ui.genotypeButton)
        plot_genotypes(window._ui, results, ("merlin", "merlinVar"), out, BATCH_IMAGES[3])
        window.close()


def capture_readsfiltering_batch(app, out):
    """Chapter 4's walkthrough, run through the window: one of the coverage plots it makes."""
    with batch_folder() as (_, results):
        window = readsfiltering_walkthrough(INSTALL, results)
        window.show()
        text, _ = run_batch(app, window._ui, window._ui.runButton)
        window.close()
        plot = os.path.join(results, "merlin_tr_dd_covPlot.png")
        if not os.path.isfile(plot):
            raise SystemExit("The reads filtering walkthrough made no %s:\n%s" % (plot, text))
        shutil.copyfile(plot, os.path.join(out, BATCH_IMAGES[2]))
        print(os.path.join(out, BATCH_IMAGES[2]))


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
        capture_genotyping_batch(app, args.out)
        capture_readsfiltering_batch(app, args.out)
        capture_genotyping_walkthrough(app, args.out)


if __name__ == "__main__":
    main()
