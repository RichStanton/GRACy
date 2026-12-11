"""`seqtk sample` draws the same subsample for the same seed (#200: seqtk 1.3 -> 1.5).

getBestAssembly.py assembles subsamples of 10%, 30%, ... 90% of the reads, twice: with seed 0, then
with the subsample's size as its seed (`-s<a*b>`), and keeps the best assembly. A seqtk that drew
different reads for a seed would change which assembly wins. The hashes are seqtk 1.3's output on a
fixed set of 1000 reads, with getBestAssembly's seeds and sizes; the bundled seqtk must match them.
"""

import hashlib
import os
import random
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
import toolrunner  # noqa: E402

SEQTK = os.path.join(REPO, "src", toolrunner.TOOLS["seqtk"][0], "bin", "seqtk")

# (seed, reads) -> sha256 of seqtk 1.3's `sample -s<seed> in.fq <reads>`.
SEQTK_13 = {
    (0, 100): "3b3a35db754760b62c3e52a8994b04bffdb711399e2290f100eb4872081cd182",
    (0, 300): "4c6e8cc6e58f201ded140b2d91d3434eaa77d299d5eb345c7ed5c392737c89f6",
    (0, 500): "ef52a5ca60594238cbe782f772df4d467cd22d8469ba52c4ad8649f7a41c091d",
    (0, 700): "4aa296a5ff8ca63efc4626518ca28e8dc05c38d1400b5a4552c68d479c81b3a7",
    (0, 900): "165b64e9e59d2edd369d3a3040efecf1122bc007089e95baf12618ef08f714f3",
    (100, 100): "9347bd89d5644fe067ba1c7679acb92783ed335d671e1311e04919da45060ab8",
    (300, 300): "3c7af0385abf12fa157d86397a0fd5a8b4d8ad874b0be63bf3645eff379f348c",
    (500, 500): "6f865ab721de6907b6eccae924da0b96e10418b0e39f60761ba565dca38d9d40",
    (700, 700): "a4e177b70056b5ed5d3ba47d310fd2e9d2ad729b620e9a6291b3d2d5d8b264a7",
    (900, 900): "c0020da5d3ddbc9dc010ac2b7eee25933c09d47d1bb7ad1fff9803db57f8075b",
}


def reads():
    r = random.Random(200)
    return "".join("@r%d/1\n%s\n+\n%s\n" % (i, "".join(r.choice("ACGT") for _ in range(30)), "I" * 30)
                   for i in range(1000))


@unittest.skipUnless(os.path.exists(SEQTK), "seqtk not installed (%s)" % SEQTK)
class SameSeedSameSubsample(unittest.TestCase):

    def test_getBestAssemblys_subsamples(self):
        with tempfile.TemporaryDirectory() as d:
            fq = os.path.join(d, "in.fq")
            with open(fq, "w") as f:
                f.write(reads())
            for (seed, n), expected in SEQTK_13.items():
                with self.subTest(seed=seed, reads=n):
                    out = subprocess.run([SEQTK, "sample", "-s%d" % seed, fq, str(n)],
                                         stdout=subprocess.PIPE, check=True).stdout
                    self.assertEqual(hashlib.sha256(out).hexdigest(), expected)


if __name__ == "__main__":
    unittest.main()
