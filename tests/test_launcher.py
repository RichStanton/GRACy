"""The launcher starts modules without a shell (#16).

src/.GRACy_main.py (built into GRACy.py by install.sh) started each module with
`os.system(python + " " + script + " " + installDir + " &")`: the shell split an install path
with a space, and with `&` and the ignored return code the button silently did nothing.
src/scripts/utils/launcher.py builds an argument list and starts it with Popen (non-blocking, like
`&`), reports a launch that can't start, and reaps finished modules so they don't linger as zombies.
Real processes, no mocks: a throwaway install folder (with spaces in its path) whose bundled
"python" is a shell script recording its arguments.
"""

import os
import shutil
import stat
import sys
import tempfile
import time
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
LAUNCHER_SRC = os.path.join(REPO, "src", ".GRACy_main.py")

import launcher  # noqa: E402


class FakeInstall(unittest.TestCase):

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="gracy launcher ")        # a space in the install path
        self.addCleanup(shutil.rmtree, self.root)
        self.inst = os.path.join(self.root, "My Tools", "GRACy") + "/"
        self.record = os.path.join(self.root, "argv.txt")
        python = self.inst + "src/condaApp/bin/python"
        os.makedirs(os.path.dirname(python))
        with open(python, "w") as fh:    # records one argument per line, then exits
            fh.write('#!/bin/sh\nfor a in "$@"; do echo "$a"; done > "%s"\nexit 0\n' % self.record)
        os.chmod(python, os.stat(python).st_mode | stat.S_IXUSR)
        for script in launcher.MODULES.values():
            path = self.inst + "src/scripts/" + script
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "w").close()

    def wait_for(self, proc, timeout=10):
        deadline = time.time() + timeout
        while proc.poll() is None and time.time() < deadline:
            time.sleep(0.05)


class Command(FakeInstall):

    def test_one_argument_per_value_even_with_spaces(self):
        self.assertEqual(launcher.module_command(self.inst, "assembly/assemblyQt.py"),
                         [self.inst + "src/condaApp/bin/python", self.inst + "src/scripts/assembly/assemblyQt.py", self.inst])

    def test_the_module_gets_its_arguments_intact(self):
        ml = launcher.ModuleLauncher(self.inst)
        proc = ml.launch(launcher.MODULES["assembly"])
        self.wait_for(proc)
        with open(self.record) as fh:
            self.assertEqual(fh.read().splitlines(), [self.inst + "src/scripts/assembly/assemblyQt.py", self.inst])

    def test_launch_does_not_wait_for_the_module(self):
        python = self.inst + "src/condaApp/bin/python"
        with open(python, "w") as fh:
            fh.write("#!/bin/sh\nsleep 5\n")
        ml = launcher.ModuleLauncher(self.inst)
        started = time.time()
        proc = ml.launch(launcher.MODULES["genotyping"])
        self.assertLess(time.time() - started, 2)
        self.assertIsNone(proc.poll())
        proc.kill()
        proc.wait()


class Failures(FakeInstall):

    def test_missing_python_is_reported(self):
        os.remove(self.inst + "src/condaApp/bin/python")
        with self.assertRaises(launcher.LaunchError) as cm:
            launcher.ModuleLauncher(self.inst).launch(launcher.MODULES["annotation"])
        self.assertIn("src/condaApp/bin/python", str(cm.exception))
        self.assertIn("install.sh", str(cm.exception))

    def test_missing_script_is_reported(self):
        os.remove(self.inst + "src/scripts/" + launcher.MODULES["snpCalling"])
        with self.assertRaises(launcher.LaunchError) as cm:
            launcher.ModuleLauncher(self.inst).launch(launcher.MODULES["snpCalling"])
        self.assertIn("snpCallingQt.py", str(cm.exception))


class Reaping(FakeInstall):

    def test_finished_modules_are_reaped(self):
        ml = launcher.ModuleLauncher(self.inst)
        proc = ml.launch(launcher.MODULES["dbsubmission"])
        self.wait_for(proc)
        self.assertEqual(ml.reap(), 0)               # nothing left running
        self.assertEqual(ml.children, [])
        self.assertIsNotNone(proc.returncode)        # waited for: no zombie
        with self.assertRaises(ProcessLookupError):
            os.kill(proc.pid, 0)

    def test_running_modules_are_kept(self):
        with open(self.inst + "src/condaApp/bin/python", "w") as fh:
            fh.write("#!/bin/sh\nsleep 5\n")
        ml = launcher.ModuleLauncher(self.inst)
        proc = ml.launch(launcher.MODULES["readsFiltering"])
        self.assertEqual(ml.reap(), 1)
        proc.kill()
        proc.wait()


class Modules(unittest.TestCase):

    def test_every_module_script_exists(self):
        self.assertEqual(len(launcher.MODULES), 6)
        for name, script in launcher.MODULES.items():
            with self.subTest(module=name):
                self.assertTrue(os.path.isfile(os.path.join(REPO, "src", "scripts", script)), script)


class LauncherSource(unittest.TestCase):

    def setUp(self):
        with open(LAUNCHER_SRC) as fh:
            self.lines = [l for l in fh.read().splitlines() if not l.lstrip().startswith("#")]
        self.src = "\n".join(self.lines)

    def test_no_shell(self):
        self.assertEqual([l for l in self.lines if "os.system" in l or "shell=True" in l or "os.popen" in l], [])

    def test_every_button_launches_its_module_through_the_helper(self):
        """The buttons come from launcher.layout(), one per module (#108, test_launcher_scaling.py);
        each calls launch(), which goes through ModuleLauncher."""
        self.assertIn("command=lambda module=module: launch(module)", self.src)
        self.assertIn("modules.launch(MODULES[name])", self.src)
        self.assertIn("ModuleLauncher(installationDirectory)", self.src)

    def test_finished_modules_are_reaped_periodically_and_failures_shown(self):
        self.assertRegex(self.src, r"\.after\(")
        self.assertIn(".reap()", self.src)
        self.assertIn("LaunchError", self.src)
        self.assertIn("showerror", self.src)


if __name__ == "__main__":
    unittest.main()
