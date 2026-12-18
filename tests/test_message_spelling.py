"""GRACy's messages are spelt right, the British way (#404).

Reads every string in GRACy's own Python (not docstrings, not the bundled envs, not scaffold_builder.py, which is
third-party and copied in unchanged) and checks it holds none of the misspellings #404 found, nor the American
spellings it replaced. ENA's `center` column keeps its name: ENA defines it.
"""

import ast
import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = ("src/conda", "src/miniforge")
THIRD_PARTY = {"src/scripts/assembly/utils/scaffold_builder.py"}
WRONG = ("analising", "gneome", "scaffodling", "retriving", "overalp", "elonged", "varscn",   # misspelt
         "analyzing", "analyze", "normalizing", "center")                                     # American
ENA_FIELD = re.compile(r"\bcenter(_name)?\b")   # dbsubmissionpipeline: ENA's column and XML attribute


def strings():
    """(path, line, text) of every string that isn't a docstring, in GRACy's own Python."""
    for dirpath, dirs, files in os.walk(os.path.join(REPO, "src")):
        rel = os.path.relpath(dirpath, REPO)
        if rel.startswith(SKIP_DIRS):
            dirs[:] = []
            continue
        for name in files:
            path = os.path.join(rel, name)
            if not name.endswith(".py") or name.startswith("._") or path in THIRD_PARTY:
                continue
            with open(os.path.join(REPO, path), encoding="utf-8", errors="replace") as fh:
                tree = ast.parse(fh.read())
            docs = {id(node.body[0].value) for node in ast.walk(tree)
                    if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                    and node.body and isinstance(node.body[0], ast.Expr)}
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
                    yield path, node.lineno, node.value


class Spelling(unittest.TestCase):

    def test_no_message_holds_a_word_404_corrected(self):
        found = []
        for path, line, text in strings():
            if path.endswith("dbsubmissionpipeline.py"):
                text = ENA_FIELD.sub("", text)
            for word in WRONG:
                if re.search(r"\b%s\b" % word, text, re.I):
                    found.append("%s:%d %r" % (path, line, text))
        self.assertEqual(found, [])

    def test_snp_calling_names_the_sample_after_a_space(self):
        with open(os.path.join(REPO, "src", "scripts", "utils", "snpcallingpipeline.py")) as fh:
            lines = [line.strip() for line in fh if "sampleName+\"....\"" in line]
        self.assertEqual(lines, ['log("Analysing sample "+sampleName+"....")'])


if __name__ == "__main__":
    unittest.main()
