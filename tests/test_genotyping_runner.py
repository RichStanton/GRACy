"""Genotyping runs its tools through the command runner (#47, ADR-0004).

- SourceGuard: no os.system() and no exit() left in genotypingQt.py: a tool failure must raise and
  fail the sample, never be ignored or close the app. No deps.
- AverageDepth: the replacement for `samtools depth ... | awk '{sum+=$3} END {print sum/NR}'`. The
  average sets the detection threshold, so it must be exactly the value the module used to read
  back from awk's output (awk prints integers as integers, other numbers with "%.6g"). Needs the
  app env's interpreter (the module imports PyQt5/matplotlib/Bio); skipped otherwise.
"""

import importlib.util
import os
import sys
import re
import shutil
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
MODULE_PATH = os.path.join(REPO, "src", "scripts", "utils", "genotypingpipeline.py")  # moved from the window (#134)


def _load():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("genotypingQt_runner", MODULE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


try:
    genotypingQt = _load()
    _IMPORT_ERR = None
except Exception as exc:  # heavy deps absent outside the app env (src/condaApp)
    genotypingQt, _IMPORT_ERR = None, exc


class SourceGuard(unittest.TestCase):

    def test_no_os_system_or_exit(self):
        bad = []
        for n, line in enumerate(open(MODULE_PATH).read().split("\n"), 1):
            code = line.split("#", 1)[0]
            if "os.system(" in code or re.search(r"(?<![\w.])(sys\.)?exit\(", code):
                bad.append("%d: %s" % (n, line.strip()))
        # The `__main__` block's sys.exit(app.exec_()) is how a Qt app ends, not a failure path.
        bad = [b for b in bad if "app.exec_()" not in b]
        self.assertEqual(bad, [])


@unittest.skipUnless(genotypingQt is not None, "genotypingQt not importable: %s" % _IMPORT_ERR)
class AverageDepth(unittest.TestCase):

    def depth_file(self, depths):
        d = tempfile.mkdtemp(prefix="geno_depth_")
        self.addCleanup(shutil.rmtree, d)
        path = os.path.join(d, "depth.txt")
        with open(path, "w") as fh:
            fh.write("".join("chr\t%d\t%d\n" % (i + 1, x) for i, x in enumerate(depths)))
        return path

    @unittest.skipUnless(shutil.which("awk"), "awk not installed")
    def test_matches_the_old_awk_output_read_back_as_a_float(self):
        import subprocess
        for depths in [(10, 20, 30), (1, 2), (1, 1, 2), (123456, 123457), (7,) * 9 + (8,),
                       (2345678, 2345679, 2345679), tuple(range(1, 235647))]:
            path = self.depth_file(depths)
            awk = subprocess.run(["awk", "{sum+=$3} END { print sum/NR}", path], stdout=subprocess.PIPE,
                                 check=True, universal_newlines=True).stdout
            self.assertEqual(genotypingQt.average_depth(path), float(awk.rstrip()), (depths[:3], awk))

    def test_empty_depth_fails_loudly(self):
        # awk would divide by zero and the module would crash reading an empty file; now it raises.
        with self.assertRaises(ValueError):
            genotypingQt.average_depth(self.depth_file([]))


if __name__ == "__main__":
    unittest.main()
