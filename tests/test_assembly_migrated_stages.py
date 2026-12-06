"""Guard: assembly stages already migrated to the command runner stay migrated (#12, #42-#45).

Why this exists
---------------
In a migrated stage every tool runs through `runner.run()` (ADR-0004), so a failure raises and
fails the sample. A single `os.system(...)` slipped back in would silently ignore failures again,
and an `exit()` would close the whole app instead of failing one sample. Add a stage to
MIGRATED_STAGES when its migration issue lands.
"""

import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The stages live in the headless pipeline since #14 (each a function, in order).
ASSEMBLY = os.path.join(REPO, "src", "scripts", "utils", "assemblypipeline.py")

# Stage number -> its header comment in assemblypipeline.py (the next stage's header ends it).
STAGE_HEADERS = [
    (1, "1 Reads quality filtering"),
    (2, "2 Denovo assembly"),
    (3, "3 Scaffold Orientation"),
    (4, "4 Create Consensus"),
    (5, "5 Refine Consensus"),
    (6, "6 Create Consensus"),
]
MIGRATED_STAGES = [1, 2, 3, 4, 5, 6]


def stage_lines(path, stage):
    lines = open(path).read().split("\n")
    starts = {n: next(i for i, l in enumerate(lines) if h in l) for n, h in STAGE_HEADERS}
    end = starts.get(stage + 1)
    if end is None:   # last stage: up to the end of the per-sample function
        end = next(i for i, l in enumerate(lines) if "All processes completed on sample" in l)
    return list(enumerate(lines[starts[stage]:end], starts[stage] + 1))


def offending(path, stage):
    bad = []
    for n, line in stage_lines(path, stage):
        code = line.split("#", 1)[0] if not line.lstrip().startswith("#") else ""
        if re.search(r"\bos\.system\(", code) or re.search(r"(?<![\w.])exit\(\)", code):
            bad.append("%d: %s" % (n, line.strip()[:120]))
    return bad


class MigratedStagesStayMigrated(unittest.TestCase):

    def test_no_os_system_or_exit_in_migrated_stages(self):
        for stage in MIGRATED_STAGES:
            with self.subTest(stage=stage):
                bad = offending(ASSEMBLY, stage)
                self.assertEqual(bad, [], "stage %d still bypasses the runner:\n%s"
                                 % (stage, "\n".join(bad)))


class NoTrivialJoinerLeft(unittest.TestCase):
    """#104: stage 5 printed "Now performing 30 steps of joinScaffold trivial…" when both joiners
    failed, but that step had been commented out since the original code (and #60 deleted
    joinScaffolds_trivial.py), so the message misled. Neither the message nor the dead lines remain."""

    def test_stage5_does_not_mention_the_trivial_joiner(self):
        text = "\n".join(l for _, l in stage_lines(ASSEMBLY, 5))
        for word in ("joinScaffold trivial", "joinScaffold_trivial", "_greedy.fasta"):
            with self.subTest(word=word):
                self.assertNotIn(word, text)

    def test_the_both_failed_branch_still_reports_the_gap(self):
        text = "\n".join(l for _, l in stage_lines(ASSEMBLY, 5))
        self.assertIn('log("Both algorithms failed on range, "+line)', text)
        self.assertIn("notRefined.write(", text)


if __name__ == "__main__":
    unittest.main()
