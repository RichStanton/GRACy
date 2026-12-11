"""A window test that fails while its batch is held is reported as a failure, and the run goes on (#207).

Each window's `DuringABatch` holds a batch on its worker thread until the test lets it finish. Its
cleanup used to release the batch without waiting for it to end, so when a test failed before its own
`finish()`, the batch ended after the window was gone: its end-of-batch slots ran on deleted widgets and
PyQt aborted the whole run ("wrapped C/C++ object of type QPushButton has been deleted"), with no
`FAIL:` line. For each of the six window test files, a subprocess runs a subclass of its `DuringABatch`
with one test that fails before `finish()`, run before the class's own tests: the run must end with
that one failure and nothing else (the late batch also wrote into the test's deleted folder).
Skipped like the window tests where PyQt5 isn't importable.
"""

import importlib.util
import os
import subprocess
import sys
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
MODULES = ("assembly", "readsfiltering", "genotyping", "snpcalling", "annotation", "dbsubmission")

SCRIPT = r"""
import sys, unittest
sys.path.insert(0, %(tests)r)
mod = __import__(%(module)r)

class Held(mod.DuringABatch):
    def test_1_deliberate(self):
        self.fail("deliberate")

    def test_2_passes(self):
        self.finish()

# The deliberate failure first, then its real neighbours (every DuringABatch test, inherited): the
# abort depends on when the failed test's window is freed, which two tests alone don't always reach.
suite = unittest.defaultTestLoader.loadTestsFromTestCase(Held)
result = unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(0 if result.wasSuccessful() else 1)
"""

HAVE_QT = importlib.util.find_spec("PyQt5") is not None


@unittest.skipUnless(HAVE_QT, "PyQt5 not importable")
class AFailureWhileABatchIsHeld(unittest.TestCase):

    def test_is_an_ordinary_failure_in_every_window(self):
        for name in MODULES:
            module = "test_%s_window" % name
            with self.subTest(window=module):
                env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
                proc = subprocess.run([sys.executable, "-c", SCRIPT % {"tests": TESTS, "module": module}],
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, timeout=120,
                                      cwd=TESTS)
                out = proc.stdout.decode("utf-8", "replace")
                self.assertEqual(proc.returncode, 1, "exit %s, not an ordinary failure:\n%s" % (proc.returncode, out[-3000:]))
                self.assertIn("FAIL: test_1_deliberate", out, out[-3000:])
                self.assertRegex(out, r"\nFAILED \(failures=1\)\n", out[-3000:])   # and no errors
                self.assertRegex(out, r"test_2_passes \(.*\) \.\.\. ok", out[-3000:])
                self.assertNotIn("has been deleted", out, out[-3000:])


if __name__ == "__main__":
    unittest.main()
