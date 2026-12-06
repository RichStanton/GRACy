"""Guard: every name the assembly window and pipeline import is used (#127).

#14 moved the pipeline out of assemblyQt.py and left the window importing 15 names it no longer
used. Stdlib-only (ast), so it runs in CI. Covers only these two files.
"""

import ast
import os
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ("src/scripts/assembly/assemblyQt.py", "src/scripts/utils/assemblypipeline.py")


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


if __name__ == "__main__":
    unittest.main()
