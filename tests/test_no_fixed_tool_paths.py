"""No code under src/ builds its own path to a tool that lives in the current env (#195).

A tool moved into `current` (#61) must be reached through the command runner's table
(toolrunner.TOOLS), or it would silently keep running the old copy left in another env: GapFiller
built `<install>/src/conda…/bin/bwa` itself, and `bowtie2-build` was run by a fixed path. The list
follows the table, so each later step's tools are checked as soon as they move.
"""

import os
import re
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(REPO, "src", "scripts")
sys.path.insert(0, os.path.join(SCRIPTS, "utils"))

import toolrunner  # noqa: E402


def current_tools():
    return sorted({names[-1] for env, *names in toolrunner.TOOLS.values() if env == "condaCurrent"})


def source_files():
    for root, _dirs, files in os.walk(SCRIPTS):
        for name in files:
            path = os.path.join(root, name)
            with open(path, "rb") as fh:
                head = fh.read(4096)
            if b"\0" not in head:            # text only: scripts with or without an extension
                yield path


class NoFixedPathToACurrentTool(unittest.TestCase):

    def test_the_current_env_has_tools(self):
        self.assertIn("samtools", current_tools())

    def test_no_src_file_names_a_bin_path_for_one(self):
        patterns = {t: re.compile(r"(conda\w*|bin)[/\\\"', ]+" + re.escape(t) + r"(?![\w.-])") for t in current_tools()}
        for path in source_files():
            with open(path, errors="replace") as fh:
                for number, line in enumerate(fh, 1):
                    for tool, pattern in patterns.items():
                        if "/bin/" in line or "conda" in line:
                            with self.subTest(file=os.path.relpath(path, REPO), line=number, tool=tool):
                                self.assertIsNone(pattern.search(line), line.strip())


if __name__ == "__main__":
    unittest.main()
