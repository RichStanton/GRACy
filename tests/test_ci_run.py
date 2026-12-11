"""CI's test runner fails on any skip it doesn't expect (#238).

CI builds every env with install.sh, so a test that skips there is a test that didn't run: its env, tool
or import is missing, or its skip condition looks at a path that no longer exists. `tests/ci_run.py` runs
the suite as `unittest discover` does, passes its result through, and fails if any test skipped that
isn't in its allow-list (test id, or a class's id, -> why it may skip in CI), printing each one and its
reason. Local runs (`python -m unittest discover -s tests`) are unchanged.
"""

import io
import re
import os
import shutil
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ci_run  # noqa: E402


class CiRun(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="ci238_")
        self.addCleanup(shutil.rmtree, self.dir)
        # Each test writes its own test_fake.py: discover mustn't reuse the last one's import.
        sys.modules.pop("test_fake", None)
        self.addCleanup(sys.modules.pop, "test_fake", None)
        path = list(sys.path)
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), path))

    def suite(self, body):
        with open(os.path.join(self.dir, "test_fake.py"), "w") as fh:
            fh.write("import unittest\n\n" + textwrap.dedent(body))

    def run_ci(self, allowed=None):
        out = io.StringIO()
        code = ci_run.main(start=self.dir, allowed={} if allowed is None else allowed, stream=out)
        return code, out.getvalue()

    def test_a_passing_suite_passes(self):
        self.suite("""
            class T(unittest.TestCase):
                def test_ok(self):
                    pass
            """)
        self.assertEqual(self.run_ci()[0], 0)

    def test_a_failing_test_fails(self):
        self.suite("""
            class T(unittest.TestCase):
                def test_bad(self):
                    self.fail("no")
            """)
        self.assertEqual(self.run_ci()[0], 1)

    def test_an_unexpected_skip_fails_and_is_named_with_its_reason(self):
        self.suite("""
            class T(unittest.TestCase):
                @unittest.skip("src/condaX not installed")
                def test_needs_x(self):
                    pass
            """)
        code, out = self.run_ci()
        self.assertEqual(code, 1)
        self.assertIn("test_fake.T.test_needs_x", out)
        self.assertIn("src/condaX not installed", out)

    def test_an_allowed_skip_passes(self):
        self.suite("""
            class T(unittest.TestCase):
                @unittest.skip("no python 2")
                def test_py2(self):
                    pass
            """)
        self.assertEqual(self.run_ci({"test_fake.T.test_py2": "why"})[0], 0)

    def test_an_allowed_class_covers_its_tests_only(self):
        self.suite("""
            @unittest.skip("no python 2")
            class T(unittest.TestCase):
                def test_a(self):
                    pass
                def test_b(self):
                    pass

            class TT(unittest.TestCase):
                @unittest.skip("other")
                def test_c(self):
                    pass
            """)
        code, out = self.run_ci({"test_fake.T": "why"})
        self.assertEqual(code, 1)
        self.assertIn("test_fake.TT.test_c", out)
        self.assertNotIn("test_fake.T.test_a", out.split("Unexpected")[-1])

    def test_the_allow_list_is_short_and_every_entry_says_why(self):
        self.assertLessEqual(len(ci_run.ALLOWED_SKIPS), 3)
        for test_id, why in ci_run.ALLOWED_SKIPS.items():
            self.assertTrue(why.strip(), test_id)

    def test_the_python2_comparison_is_allowed(self):
        # src/conda2 (Python 2, before #17) isn't installed by install.sh any more.
        allowed = ci_run.ALLOWED_SKIPS
        self.assertIn("test_scaffold_builder_py3.Py2DictOrder."
                      "test_matches_real_python2_on_random_insert_and_delete_sequences", allowed)



class SkipMessagesNameTodaysEnvs(unittest.TestCase):
    """A skip's reason is what CI prints for an unexpected skip: it names the env the test checks, not
    the pre-#193 `src/conda` ("the bundled python", "run with src/conda/bin/python")."""

    STALE = re.compile(r"bundled (python|conda env|seqtk|samtools|prinseq|bcftools|tabix)|src/conda\b(?![A-Z2])")

    def test_no_skip_message_names_the_old_env(self):
        found = []
        for name in sorted(os.listdir(HERE)):
            if not name.endswith(".py") or name == "test_ci_run.py":
                continue
            text = open(os.path.join(HERE, name)).read()
            for m in re.finditer(r"(skipUnless|skipIf|skipTest)\((.|\n){0,240}?\)\s*$", text, re.M):
                if self.STALE.search(m.group(0)):
                    found.append("%s: %s" % (name, " ".join(m.group(0).split())[:160]))
        self.assertEqual(found, [])

if __name__ == "__main__":
    unittest.main()
