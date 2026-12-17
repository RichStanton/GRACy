"""Run the test suite as CI does (#238): `unittest discover -s tests`, failing on any unexpected skip.

CI builds every env with install.sh, so a skip there means a test didn't run: its env, tool or import is
missing, or its skip condition looks at a path that no longer exists. Each skip CI may have is listed in
ALLOWED_SKIPS (a test id, or a class's id, -> why). Anything else that skips is printed with its reason
and fails the run. Local runs (`python -m unittest discover -s tests`) are unchanged: on a partial
install their skips stay quiet.

    QT_QPA_PLATFORM=offscreen src/condaApp/bin/python tests/ci_run.py
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))

ALLOWED_SKIPS = {
    "test_scaffold_builder_py3.Py2DictOrder.test_matches_real_python2_on_random_insert_and_delete_sequences":
        "compares with a real Python 2 (src/conda2, before #17), which install.sh no longer installs; the "
        "recorded Python 2 order is still checked by the class's other tests",
    "test_manual.TheBuild.test_a_link_lands_in_its_own_chapter_when_chapters_share_a_heading":
        "needs the docs env (pandoc, typst), which this job doesn't install; runs in manual.yml (#370)",
    "test_name_and_version.TheManualsTitlePage.test_names_gracy_ng_and_the_version_from_pyproject":
        "needs the docs env (pandoc, typst), which this job doesn't install; runs in manual.yml (#394)",
}


def _allowed(test_id, allowed):
    return any(test_id == key or test_id.startswith(key + ".") for key in allowed)


def main(start=HERE, allowed=None, stream=None):
    """Run the suite under `start`; 0 if it passed with no skip outside `allowed`, else 1."""
    allowed = ALLOWED_SKIPS if allowed is None else allowed
    stream = sys.stderr if stream is None else stream
    suite = unittest.defaultTestLoader.discover(start, top_level_dir=start)
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    unexpected = [(test.id(), reason) for test, reason in result.skipped if not _allowed(test.id(), allowed)]
    if unexpected:
        stream.write("\nUnexpected skips in CI (%d): each is a test that didn't run. Install what it needs, fix "
                     "its skip condition, or add it to ALLOWED_SKIPS in tests/ci_run.py with why.\n"
                     % len(unexpected))
        for test_id, reason in unexpected:
            stream.write("  %s: %s\n" % (test_id, reason))
    return 0 if result.wasSuccessful() and not unexpected else 1


if __name__ == "__main__":
    sys.exit(main())
