"""Guards from #127: every name the assembly window and pipeline import is used; no idle waits.

#14 moved the pipeline out of assemblyQt.py and left the window importing 15 names it no longer
used. #147 added reads filtering's window and pipeline (#133's move), #151 genotyping's window,
pipeline and plot (#134's), #156 SNP calling's window and pipeline (#135's), #162 annotation's window and
pipeline (#136's). Stdlib-only (ast), so it runs in CI. Covers only these eleven files.
"""

import ast
import os
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ("src/scripts/assembly/assemblyQt.py", "src/scripts/utils/assemblypipeline.py",
         "src/scripts/readsFiltering/readsFilteringQt.py", "src/scripts/utils/readsfilteringpipeline.py",
         "src/scripts/genotyping/genotypingQt.py", "src/scripts/utils/genotypingpipeline.py",
         "src/scripts/utils/genotypeplot.py",
         "src/scripts/snpCalling/snpCallingQt.py", "src/scripts/utils/snpcallingpipeline.py",
         "src/scripts/annotation/annotationQt.py", "src/scripts/utils/annotationpipeline.py",
         "src/scripts/dbsubmission/dbsubmissionQt.py", "src/scripts/utils/dbsubmissionpipeline.py")


def unused_imports(path):
    with open(path) as fh:
        tree = ast.parse(fh.read())
    imported = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                name = alias.asname or alias.name.split(".")[0]
                imported.setdefault(name, node.lineno)
    used = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    return sorted(name for name in imported if name not in used)


class NoUnusedImports(unittest.TestCase):

    def test_every_imported_name_is_used(self):
        for rel in FILES:
            with self.subTest(file=rel):
                self.assertEqual(unused_imports(os.path.join(REPO, rel)), [])



class NoIdleWaits(unittest.TestCase):
    """#127: stage 1 slept a second before reading a closed file's first line, for nothing."""

    def test_the_pipeline_does_not_sleep(self):
        with open(os.path.join(REPO, FILES[1])) as fh:
            self.assertNotIn("time.sleep(", fh.read())


if __name__ == "__main__":
    unittest.main()
