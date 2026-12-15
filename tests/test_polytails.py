"""SNP calling's poly-G/C tail trimming (#337): utils/polytails.py, which replaced trimPolyN.py.

A tail is the longest stretch at a read's 3' end, of at least 10 bases, in which at least 90% are G (or at
least 90% are C), and which starts with that base. Only the tail is cut; a read without one is left whole.
A pair with a read under 80 bases afterwards is removed. trimPolyN.py cut 40 bases off every read, so
reads under 120 bases gave no SNPs at all.
"""

import os
import random
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import polytails  # noqa: E402


def body(n, seed):
    """Random sequence ending in 8 bases that are neither G nor C: a tail added after it can take in up to a
    tenth of its length in other bases, so this keeps any G or C of the random part out of it."""
    rng = random.Random(seed)
    return "".join(rng.choice("ACGT") for _ in range(n - 8)) + "TATATATA"


class Tail(unittest.TestCase):
    """polytails.tail_length(seq): how many bases at the end are a tail."""

    def test_no_tail(self):
        self.assertEqual(polytails.tail_length(body(150, 1)), 0)

    def test_a_pure_g_tail(self):
        self.assertEqual(polytails.tail_length(body(110, 2) + "G" * 40), 40)

    def test_a_c_tail(self):
        self.assertEqual(polytails.tail_length(body(130, 3) + "C" * 20), 20)

    def test_ten_bases_is_a_tail_nine_is_not(self):
        self.assertEqual(polytails.tail_length(body(140, 4) + "G" * 10), 10)
        self.assertEqual(polytails.tail_length(body(141, 4) + "G" * 9), 0)

    def test_a_tail_with_a_mismatch_is_one_tail(self):
        # 25 bases, 24 of them G: 96%. An unbroken-run rule would stop at the A and leave 12 Gs.
        self.assertEqual(polytails.tail_length(body(125, 5) + "G" * 12 + "A" + "G" * 12), 25)

    def test_the_tail_starts_with_its_base(self):
        # The Gs before the A aren't followed by enough Gs to keep 90%: the tail is the last 12.
        self.assertEqual(polytails.tail_length(body(120, 6) + "GGA" + "T" + "G" * 12), 12)

    def test_too_many_mismatches_end_the_tail(self):
        # Reading back from the end: 20 Gs, then T, G, A, G, T, G ...: 22 bases are 21 G (95%), 24 are 22 G
        # (92%), 26 would be 23 G (88%). The longest stretch that keeps 90% and starts with a G is 24.
        self.assertEqual(polytails.tail_length(body(120, 7) + "GTGAGTGAGT" + "G" * 20), 24)
        # A single G further back, after nine other bases, can't keep 90%.
        self.assertEqual(polytails.tail_length(body(120, 8) + "GAAAAAAAAA" + "G" * 20), 20)

    def test_exactly_90_percent_is_a_tail(self):
        # 20 bases with 2 others (#337's grilling: at least 90%); a share in floating point lost these.
        self.assertEqual(polytails.tail_length(body(100, 9) + "GGGGGGTGGAGGGGGGGGGG"), 20)
        self.assertEqual(polytails.tail_length("GGGGGGTGGAGGGGGGGGGG"), 20)

    def test_a_read_of_nothing_but_g(self):
        self.assertEqual(polytails.tail_length("G" * 150), 150)

    def test_a_short_read(self):
        self.assertEqual(polytails.tail_length("GGG"), 0)
        self.assertEqual(polytails.tail_length(""), 0)


class TrimPair(unittest.TestCase):
    """polytails.trim_poly_tails(read1, read2, out1, out2): the files, and what it did."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def path(self, name):
        return os.path.join(self.dir, name)

    def write(self, name, seqs):
        with open(self.path(name), "w") as fh:
            for i, s in enumerate(seqs):
                fh.write("@r%d/%s\n%s\n+\n%s\n" % (i, name[-7], s, "".join(chr(33 + 30 + j % 10) for j in range(len(s)))))

    def read(self, name):
        with open(self.path(name)) as fh:
            lines = fh.read().split("\n")
        return [(lines[i], lines[i + 1], lines[i + 3]) for i in range(0, len(lines) - 1, 4)]

    def trim(self, seqs1, seqs2):
        self.write("in_1.fastq", seqs1)
        self.write("in_2.fastq", seqs2)
        return polytails.trim_poly_tails(self.path("in_1.fastq"), self.path("in_2.fastq"),
                                         self.path("out_1.fastq"), self.path("out_2.fastq"))

    def test_reads_without_a_tail_are_left_whole(self):
        # The case #337 was filed for: 100-base reads, which trimPolyN.py removed entirely.
        r1, r2 = [body(100, 10), body(150, 11)], [body(100, 12), body(150, 13)]
        counts = self.trim(r1, r2)
        self.assertEqual([s for _, s, _ in self.read("out_1.fastq")], r1)
        self.assertEqual([s for _, s, _ in self.read("out_2.fastq")], r2)
        self.assertEqual((counts.g, counts.c, counts.pairs_removed), (0, 0, 0))

    def test_only_the_tail_is_cut_and_the_qualities_with_it(self):
        kept = body(110, 14)
        counts = self.trim([kept + "G" * 40], [body(150, 15)])
        (header, seq, qual), = self.read("out_1.fastq")
        self.assertEqual((header, seq), ("@r0/1", kept))
        self.assertEqual(qual, "".join(chr(33 + 30 + j % 10) for j in range(110)))
        self.assertEqual((counts.g, counts.c, counts.pairs_removed), (1, 0, 0))

    def test_c_tails_are_counted_apart(self):
        counts = self.trim([body(130, 16) + "C" * 20], [body(140, 17) + "G" * 10])
        self.assertEqual((counts.g, counts.c, counts.pairs_removed), (1, 1, 0))

    def test_a_pair_with_a_read_under_80_after_trimming_is_removed(self):
        counts = self.trim([body(79, 18), "G" * 150, body(80, 19), body(100, 20) + "G" * 30],
                           [body(150, 21), body(150, 22), body(80, 23), body(150, 24)])
        self.assertEqual([h for h, _, _ in self.read("out_1.fastq")], ["@r2/1", "@r3/1"])
        self.assertEqual([h for h, _, _ in self.read("out_2.fastq")], ["@r2/2", "@r3/2"])
        self.assertEqual((counts.g, counts.c, counts.pairs_removed), (2, 0, 2))

    def test_the_inputs_are_left_as_they_are(self):
        r1 = [body(110, 25) + "G" * 40]
        self.trim(r1, [body(150, 26)])
        self.assertEqual([s for _, s, _ in self.read("in_1.fastq")], r1)

    def test_the_log_line(self):
        self.assertEqual(polytails.Counts(g=918, c=322, pairs_removed=37).line(),
                         "poly-G/C tails: 1,240 reads trimmed (918 G, 322 C), "
                         "37 pairs left under 80 bases and removed")


if __name__ == "__main__":
    unittest.main()
