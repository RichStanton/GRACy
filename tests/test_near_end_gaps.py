"""#103: gaps near a genome end reach stage 5, which reports them without trying them.

Before #103, `maskLowCoverage.py` dropped a *thin* gap (depth 1-2, or N bases) within 3 kb of a
genome end, and never found an *uncovered* stretch (no pileup rows) before the first row or after
the last. Stage 5 then skipped any near-end gap that did reach it, without a report. Decided on
#103: stage 5's check (`gapreport.near_end`) is the only place the 3 kb rule is applied, so
`maskLowCoverage.py` lists every gap, and stage 5 writes a `gapreport.NEAR_END` line for each
near-end gap it skips, except an *edge taper* (`gapreport.edge_taper`): a stretch under 100 bp
touching the first or last base, where reads just run out. Every genome has those, so the
coverage-gap smoke test (#58) checks end to end that none is reported. A planned window C near the
start was dropped: with no reads there the assembly just starts after it, so it never makes a gap.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_assembly_helpers_fail_loudly import HelperTestCase  # noqa: E402

LENGTH = 15000


class MaskLowCoverageListsNearEndGaps(HelperTestCase):

    def ranges(self, depth_at, length=LENGTH):
        """Run maskLowCoverage.py on a `length` bp genome whose depth at each position is
        `depth_at(pos)` (0: no pileup row); return Nranges_smooth.txt as (start, end) pairs."""
        self.write("ref.fasta", ">finalScaffold\n" + "A" * length + "\n")
        rows = []
        for pos in range(1, length + 1):
            depth = depth_at(pos)
            if depth:
                rows.append("finalScaffold\t%d\tA\t%d\t%s\t%s" % (pos, depth, "." * depth, "I" * depth))
        self.write("pileup.txt", "\n".join(rows) + "\n")
        proc = self.helper("maskLowCoverage.py", "ref.fasta", "pileup.txt")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        path = os.path.join(self.work, "Nranges_smooth.txt")
        if not os.path.exists(path):
            return []
        with open(path) as fh:
            return [tuple(int(v) for v in l.split("\t")) for l in fh.read().splitlines() if l]

    def test_a_thin_gap_near_the_start_is_listed(self):
        found = self.ranges(lambda pos: 1 if 1500 <= pos <= 2000 else 10)
        self.assertEqual(found, [(1500, 2001)])

    def test_a_thin_gap_near_the_end_is_listed(self):
        found = self.ranges(lambda pos: 1 if 13000 <= pos <= 13500 else 10)
        self.assertEqual(found, [(13000, 13501)])

    def test_an_uncovered_stretch_before_the_first_row_is_listed(self):
        found = self.ranges(lambda pos: 0 if pos <= 1000 else 10)
        self.assertEqual(found, [(1, 1001)])

    def test_an_uncovered_stretch_after_the_last_row_is_listed(self):
        found = self.ranges(lambda pos: 0 if pos > 14000 else 10)
        self.assertEqual(found, [(14000, LENGTH)])

    def test_full_coverage_lists_nothing(self):
        self.assertEqual(self.ranges(lambda pos: 10), [])

    def test_a_gap_in_the_middle_is_still_listed_once(self):
        found = self.ranges(lambda pos: 0 if 7000 <= pos <= 7200 else 10)
        self.assertEqual(found, [(6999, 7201)])


if __name__ == "__main__":
    unittest.main()
