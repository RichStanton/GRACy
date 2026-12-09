"""`bcftools consensus` is given its reference with `-f`, never on stdin (#197).

GRACy used to feed the reference FASTA on stdin with no `-f`; bcftools' manual never says that
works, and only one example relies on it. Both sites (assembly's portion helper for stages 4 and 6,
and its final consensus) name the reference explicitly, so a bcftools upgrade can't silently stop
reading it.
"""

import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "src")


def consensus_calls():
    """[(relative path, call text)] for every runner.run("bcftools", "consensus", ...) under src/."""
    calls = []
    for root, dirs, files in os.walk(SRC):
        dirs[:] = [d for d in dirs if not d.startswith("conda") and d != "miniforge"]
        for name in files:
            if name.endswith(".py"):
                path = os.path.join(root, name)
                with open(path, errors="replace") as fh:
                    text = fh.read()
                for m in re.finditer(r'runner\.run\("bcftools",\s*"consensus"[^\n]*', text):
                    calls.append((os.path.relpath(path, REPO), m.group(0)))
    return calls


class ConsensusNamesItsReference(unittest.TestCase):

    def test_there_are_exactly_two_sites(self):
        calls = consensus_calls()
        self.assertEqual(len(calls), 2, calls)
        self.assertEqual({path for path, _ in calls}, {os.path.join("src", "scripts", "utils", "assemblypipeline.py")})

    def test_each_passes_f_and_nothing_on_stdin(self):
        for _path, call in consensus_calls():
            with self.subTest(call=call):
                self.assertRegex(call, r'"consensus",\s*"-f",\s*\w')
                self.assertNotIn("stdin=", call)


if __name__ == "__main__":
    unittest.main()
