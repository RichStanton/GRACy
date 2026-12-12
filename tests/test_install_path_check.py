"""install.sh refuses an installation directory it can't support (#96).

Miniconda refuses install prefixes containing spaces, but install.sh passed it the relative
`-p ./conda`, which slipped past that check: an install under such a path "succeeded" and then
failed as `./GRACy.py: bad interpreter` (a #! line can't contain a space). install.sh also writes the
path unescaped into GRACy.py's Python string. So the installation directory (the logical $(pwd))
must not contain whitespace or any of " ' \\ $ `, and install.sh checks that first, before touching
anything (decisions on #96).

- Rule: src/scripts/utils/check_install_path.sh refuses each character, naming it; clean paths
  (non-ASCII included) pass.
- Real install.sh: run from a temp `My Tools/GRACy`, it stops with the message and leaves the folder
  byte-for-byte unchanged. A stub wget that fails, and no network (unshare -rn) where available,
  mean a broken check couldn't start a download.
- Order: the check is install.sh's first command, before GRACy.py is written.
"""

import os
import shutil
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALL_SH = os.path.join(REPO, "install.sh")
CHECK_REL = os.path.join("src", "scripts", "utils", "check_install_path.sh")
CHECK = os.path.join(REPO, CHECK_REL)
CHECK_LINE = 'bash ./src/scripts/utils/check_install_path.sh "$(pwd)" || exit 1'

BAD = {
    " ": "a space",
    "\t": "a tab",
    "\n": "a newline",
    '"': 'a double quote (")',
    "'": "a single quote (')",
    "\\": "a backslash (\\)",
    "$": "a dollar sign ($)",
    "`": "a backtick (`)",
}


def check(path):
    return subprocess.run(["bash", CHECK, path], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True)


class Rule(unittest.TestCase):

    def test_each_character_is_refused_and_named(self):
        for char, name in BAD.items():
            with self.subTest(char=repr(char)):
                proc = check("/home/me/GRA%sCy" % char)
                self.assertEqual(proc.returncode, 1)
                self.assertIn(name, proc.stderr)
                self.assertIn("install.sh", proc.stderr)

    def test_several_characters_are_all_named(self):
        proc = check("/data/Lab Share/$GRACy")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("a space", proc.stderr)
        self.assertIn("a dollar sign ($)", proc.stderr)

    def test_clean_paths_pass_silently(self):
        for path in ("/home/me/GRACy", "/home/josé/GRACy", "/data/lab-share_1/v2.0+x/me@site,old/GRACy", "/"):
            with self.subTest(path=path):
                proc = check(path)
                self.assertEqual((proc.returncode, proc.stdout, proc.stderr), (0, "", ""))


def unshare_works():
    try:
        return subprocess.run(["unshare", "-rn", "true"], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL).returncode == 0
    except OSError:
        return False


def snapshot(root):
    out = {}
    for dirpath, dirs, files in os.walk(root):
        for name in dirs + files:
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root)
            out[rel] = None if os.path.isdir(path) else open(path, "rb").read()
    return out


class RealInstallSh(unittest.TestCase):

    def test_refuses_before_touching_anything(self):
        root = tempfile.mkdtemp(prefix="install_path_")
        self.addCleanup(shutil.rmtree, root)
        inst = os.path.join(root, "My Tools", "GRACy")
        os.makedirs(os.path.dirname(os.path.join(inst, CHECK_REL)))
        shutil.copy(INSTALL_SH, inst)
        shutil.copy(CHECK, os.path.join(inst, CHECK_REL))
        # Safety net if the check were broken: wget fails at once (and leaves a trace), no network.
        stubs = os.path.join(root, "stubs")
        os.makedirs(stubs)
        trace = os.path.join(root, "wget_called")
        with open(os.path.join(stubs, "wget"), "w") as fh:
            fh.write("#!/bin/sh\ntouch '%s'\nexit 1\n" % trace)
        os.chmod(os.path.join(stubs, "wget"), 0o755)
        before = snapshot(inst)
        command = (["unshare", "-rn"] if unshare_works() else []) + ["timeout", "60", "bash", "install.sh"]
        env = dict(os.environ, PATH=stubs + os.pathsep + os.environ.get("PATH", ""))
        proc = subprocess.run(command, cwd=inst, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("a space", proc.stderr)
        self.assertEqual(snapshot(inst), before)          # no GRACy.py, no src/installation.log, nothing
        self.assertFalse(os.path.exists(trace), "install.sh got as far as downloading")


class Order(unittest.TestCase):

    def test_the_check_is_the_first_command(self):
        with open(INSTALL_SH) as fh:
            lines = [l.strip() for l in fh.read().splitlines()]
        commands = [l for l in lines if l and not l.startswith("#")]
        self.assertEqual(commands[0], CHECK_LINE)
        self.assertLess(lines.index(CHECK_LINE), next(i for i, l in enumerate(lines) if "GRACy.py" in l))


class Manual(unittest.TestCase):

    def test_requirement_is_documented(self):   # in the README until #267
        with open(os.path.join(REPO, "docs", "manual", "02-installing.md")) as fh:
            text = fh.read()
        self.assertIn("must not contain whitespace", text)
        for char in ('"', "'", "\\", "$", "`"):
            self.assertIn("`%s`" % char if char != "`" else "`` ` ``", text)


if __name__ == "__main__":
    unittest.main()
