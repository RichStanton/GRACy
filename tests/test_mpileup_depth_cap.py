"""Every `samtools mpileup` caps depth at 8000 reads, written explicitly (#208).

samtools 1.3.1 capped mpileup at 250 reads per position; #194 kept that with `-d 250` when samtools
moved to 1.25, whose default is 8000 (since 1.9). HCMV samples are routinely deeper than 250x, so
varscan's consensus frequencies came from a capped, positionally skewed subset of the reads (mpileup
keeps the first reads it meets). #208 raised the cap to 8000, samtools' own default, pinned so a future
default can't move it. Not `-d 0`: unlimited makes time and memory grow with depth on cultured samples.
There are exactly 3 sites (assembly's portion helper, its gap/end pileup and its final consensus); a
new one must choose its cap.
"""

import os
import re
import sys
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


class EveryMpileupCapsAt8000(unittest.TestCase):

    def test_there_are_exactly_three_sites(self):
        calls = mpileup_calls()
        self.assertEqual(len(calls), 3, calls)
        self.assertEqual({path for path, _ in calls}, {os.path.join("src", "scripts", "utils", "assemblypipeline.py")})

    def test_each_passes_d_8000(self):
        for path, call in mpileup_calls():
            with self.subTest(call=call):
                self.assertIn('"-d", "8000"', call)

    def test_the_logged_cap_is_the_one_passed(self):
        # logFile.log's "Coverage reaches N reads" line counts against pileupcap.MPILEUP_CAP.
        sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
        import pileupcap
        for path, call in mpileup_calls():
            with self.subTest(call=call):
                self.assertIn('"-d", "%d"' % pileupcap.MPILEUP_CAP, call)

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
