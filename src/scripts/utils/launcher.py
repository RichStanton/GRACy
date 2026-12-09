"""Start GRACy's modules from the launcher without a shell (#16). Python 3.7, stdlib only.

The launcher used `os.system(python + " " + script + " " + installDir + " &")`: an install path
with a space was split by the shell, and with `&` and the ignored return code the button silently
did nothing. Here the command is an argument list started with Popen, which doesn't wait (like `&`).
A launch that can't start raises LaunchError (the launcher shows it). Finished modules are reaped by
reap(), which the launcher calls periodically, so closed modules don't linger as zombies.
"""

import os
import subprocess

# Button -> module script under src/scripts/.
MODULES = {
    "readsFiltering": "readsFiltering/readsFilteringQt.py",
    "assembly": "assembly/assemblyQt.py",
    "genotyping": "genotyping/genotypingQt.py",
    "annotation": "annotation/annotationQt.py",
    "snpCalling": "snpCalling/snpCallingQt.py",
    "dbsubmission": "dbsubmission/dbsubmissionQt.py",
}


class LaunchError(Exception):
    """A module couldn't be started (e.g. the bundled python or the module script is missing)."""


def module_command(installation_directory, script):
    """[bundled python, module script, installation directory]: what GRACy.py always ran."""
    return [installation_directory + "src/condaApp/bin/python",   # the app env (#193)
            installation_directory + "src/scripts/" + script,
            installation_directory]


class ModuleLauncher:
    def __init__(self, installation_directory):
        self.installation_directory = installation_directory
        self.children = []

    def launch(self, script):
        """Start a module and return its process, without waiting for it."""
        command = module_command(self.installation_directory, script)
        for path, what in ((command[0], "GRACy's bundled python"), (command[1], "the module")):
            if not os.path.isfile(path):
                raise LaunchError("Cannot start %s: %s not found at\n%s\n(run install.sh)" % (script, what, path))
        try:
            proc = subprocess.Popen(command)
        except OSError as exc:
            raise LaunchError("Cannot start %s: %s" % (script, exc))
        self.children.append(proc)
        return proc

    def reap(self):
        """Collect modules that have exited; return how many are still running."""
        self.children = [p for p in self.children if p.poll() is None]
        return len(self.children)


# The launcher window as designed, at scale 1 (#108): its size, then each module's button
# (module, icon in src/GUI/IconsFinal/, x, y, icon size), then the GRACy logo (icon, x, y, size).
WINDOW = (1000, 700)
TILES = [
    ("readsFiltering", "filtering.jpg", 30, 30, 200),
    ("genotyping", "Classification.jpg", 280, 30, 200),
    ("assembly", "Assembly.jpg", 530, 30, 200),
    ("annotation", "Annotation.jpg", 780, 30, 200),
    ("snpCalling", "SNPcalling.jpg", 30, 280, 200),
    ("dbsubmission", "DB.jpg", 280, 280, 200),
]
LOGO = ("IconGRACy.jpg", 820, 520, 150)


def layout(factor):
    """The launcher window scaled by factor (from uiscale), in whole pixels."""
    def px(value):
        return int(value * factor + 0.5)
    return {"window": (px(WINDOW[0]), px(WINDOW[1])),
            "tiles": [(module, icon, px(x), px(y), px(size)) for module, icon, x, y, size in TILES],
            "logo": (LOGO[0], px(LOGO[1]), px(LOGO[2]), px(LOGO[3]))}
