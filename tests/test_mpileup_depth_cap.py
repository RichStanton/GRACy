"""Every `samtools mpileup` keeps the 250-read depth cap it had under samtools 1.3.1 (#194).

samtools 1.9 raised mpileup's default cap from 250 to 8000. HCMV samples are routinely deeper than
250x, so without `-d 250` varscan would see more reads and the consensus frequencies would move: a
change of method, not of tool, left for #208. There are exactly 3 sites (assembly's portion helper,
its gap/end pileup and its final consensus); a new one must choose its cap, and #208 changes them.
"""

import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "src")


def mpileup_calls():
    """[(relative path, call text)] for every runner.run("samtools", "mpileup", ...) under src/."""
    calls = []
    for root, dirs, files in os.walk(SRC):
        dirs[:] = [d for d in dirs if not d.startswith("conda") and d != "miniforge"]
        for name in files:
            if name.endswith(".py"):
                path = os.path.join(root, name)
                with open(path, errors="replace") as fh:
                    text = fh.read()
                for m in re.finditer(r'runner\.run\("samtools",\s*"mpileup"[^\n]*', text):
                    calls.append((os.path.relpath(path, REPO), m.group(0)))
    return calls


class EveryMpileupKeepsTheOldCap(unittest.TestCase):

    def test_there_are_exactly_three_sites(self):
        calls = mpileup_calls()
        self.assertEqual(len(calls), 3, calls)
        self.assertEqual({path for path, _ in calls}, {os.path.join("src", "scripts", "utils", "assemblypipeline.py")})

    def test_each_passes_d_250(self):
        for path, call in mpileup_calls():
            with self.subTest(call=call):
                self.assertIn('"-d", "250"', call)

    def test_no_samtools_mpileup_outside_the_runner(self):
        # A pileup run any other way would escape this check.
        for root, dirs, files in os.walk(SRC):
            dirs[:] = [d for d in dirs if not d.startswith("conda") and d != "miniforge"]
            for name in files:
                if name.endswith((".py", ".sh")):
                    with open(os.path.join(root, name), errors="replace") as fh:
                        for line in fh:
                            if "mpileup" in line and "samtools" in line and not line.lstrip().startswith("#"):
                                with self.subTest(file=name, line=line.strip()):
                                    self.assertIn('runner.run("samtools", "mpileup"', line)


if __name__ == "__main__":
    unittest.main()
