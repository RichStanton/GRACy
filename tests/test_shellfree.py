"""shellfree: Python stand-ins for the awk / wc parts of shell pipes (#46, #47).

The values feed results (the detection threshold in genotyping; read counts, coverage and breadth
in the reads-filtering summary table), so each must equal what the old pipe produced. Compared with
the real awk / wc where installed.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import shellfree  # noqa: E402


class Files(unittest.TestCase):

    def write(self, text):
        d = tempfile.mkdtemp(prefix="shellfree_")
        self.addCleanup(shutil.rmtree, d)
        path = os.path.join(d, "f.txt")
        with open(path, "w") as fh:
            fh.write(text)
        return path


class AverageDepth(Files):

    @unittest.skipUnless(shutil.which("awk"), "awk not installed")
    def test_matches_awk_read_back_as_a_float(self):
        for depths in [(10, 20, 30), (1, 2), (1, 1, 2), (123456, 123457), (2345678, 2345679, 2345679),
                       tuple(range(1, 235647))]:
            path = self.write("".join("g\t%d\t%d\n" % (i + 1, x) for i, x in enumerate(depths)))
            awk = subprocess.run(["awk", "{sum+=$3} END { print sum/NR}", path], stdout=subprocess.PIPE,
                                 check=True, universal_newlines=True).stdout
            self.assertEqual(shellfree.average_depth(path), float(awk.rstrip()), depths[:3])

    def test_no_covered_positions_is_none(self):   # not 0, and not an error: the module decides (#289)
        self.assertIsNone(shellfree.average_depth(self.write("")))


class CountLines(Files):

    @unittest.skipUnless(shutil.which("wc"), "wc not installed")
    def test_matches_wc_l(self):
        for text in ["", "a\n", "a\nb\n", "a\nb", "\n\n\n", "x" * 100000 + "\n" * 70000]:
            path = self.write(text)
            wc = subprocess.run(["wc", "-l", path], stdout=subprocess.PIPE, check=True,
                                universal_newlines=True).stdout
            self.assertEqual(shellfree.count_lines(path), int(wc.split()[0]), repr(text[:10]))


if __name__ == "__main__":
    unittest.main()
