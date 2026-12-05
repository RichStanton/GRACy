"""textsort.sort_numeric_desc replaces `sort -kN rn,N rn [-kM rn,M rn]` without a shell (#49).

Annotation picks each locus's best protein model from tblastn hits sorted this way, and tied
bit scores are common (the models are close variants), so ties must break exactly as GNU sort
breaks them: by the whole line, compared in the locale's collation (LC_ALL / LC_COLLATE / LANG).
Compared here with the real /usr/bin/sort in every locale available among C, C.UTF-8, en_US.UTF-8.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import textsort  # noqa: E402

# BLAST outfmt-6-like lines: many ties on identity (col 3) and bit score (col 12), names differing
# in case, digits and punctuation, a short line, a blank-padded number and a negative one.
LINES = [
    "UL54_Merlin\tg\t99.5\t10\t0\t0\t1\t10\t1\t10\t1e-50\t523",
    "ul54_TB40\tg\t99.5\t10\t0\t0\t1\t10\t1\t10\t1e-50\t523",
    "UL54-AD169\tg\t100.0\t10\t0\t0\t1\t10\t1\t10\t1e-50\t523",
    "UL54_Merlin\tg\t98.1\t10\t0\t0\t1\t10\t1\t10\t1e-40\t 98.4",
    "UL54_10\tg\t99.5\t10\t0\t0\t1\t10\t1\t10\t1e-50\t523",
    "UL54_9\tg\t99.5\t10\t0\t0\t1\t10\t1\t10\t1e-50\t523.0",
    "Ul54_merlin\tg\t97\t10\t0\t0\t1\t10\t1\t10\t1e-30\t1004",
    "UL54 _x\tg\t97\t10\t0\t0\t1\t10\t1\t10\t1e-30\t-5",
    "short\tline",
    "UL54_Merlin\tg\t99.5\t10\t0\t0\t1\t10\t1\t10\t1e-50\t523",
]


def available_locales():
    try:
        out = subprocess.run(["locale", "-a"], stdout=subprocess.PIPE, universal_newlines=True).stdout
    except OSError:
        return ["C"]
    have = {l.lower().replace("utf8", "utf-8") for l in out.split()}
    return [l for l in ("C", "C.UTF-8", "en_US.UTF-8") if l == "C" or l.lower() in have]


@unittest.skipUnless(shutil.which("sort"), "GNU sort not installed")
class MatchesGnuSort(unittest.TestCase):

    def gnu(self, keys, lines, loc):
        d = tempfile.mkdtemp(prefix="textsort_")
        self.addCleanup(shutil.rmtree, d)
        path = os.path.join(d, "in.txt")
        with open(path, "w") as fh:
            fh.write("".join(l + "\n" for l in lines))
        args = ["sort"] + ["-k%drn,%drn" % (k, k) for k in keys] + [path]
        env = dict(os.environ, LC_ALL=loc)
        return subprocess.run(args, stdout=subprocess.PIPE, env=env, check=True,
                              universal_newlines=True).stdout.splitlines()

    def test_same_order_as_gnu_sort_in_each_locale(self):
        for loc in available_locales():
            for keys in ([12], [3, 12], [4, 12]):
                with self.subTest(locale=loc, keys=keys):
                    self.assertEqual(textsort.sort_numeric_desc(LINES, keys, collation_locale=loc),
                                     self.gnu(keys, LINES, loc))


class NumericKey(unittest.TestCase):

    def test_leading_number_like_sort_n(self):
        self.assertEqual(textsort.numeric_prefix(" 98.4"), 98.4)
        self.assertEqual(textsort.numeric_prefix("1.5e+03"), 1.5)   # sort -n stops at "e"
        self.assertEqual(textsort.numeric_prefix(""), 0.0)
        self.assertEqual(textsort.numeric_prefix("-5"), -5.0)
        self.assertEqual(textsort.numeric_prefix("abc"), 0.0)


if __name__ == "__main__":
    unittest.main()
