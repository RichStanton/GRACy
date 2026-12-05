"""Reads filtering runs its tools through the command runner (#46, ADR-0004).

SourceGuard: no os.system(), exit() or the old flush-wait time.sleep() left in readsFilteringQt.py,
and the dead non-Qt twin readsQualityCheck.py (referenced by nothing) is gone. No deps.
"""

import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDER = os.path.join(REPO, "src", "scripts", "readsFiltering")


class SourceGuard(unittest.TestCase):

    def test_no_os_system_exit_or_sleep(self):
        bad = []
        for n, line in enumerate(open(os.path.join(FOLDER, "readsFilteringQt.py")).read().split("\n"), 1):
            code = line.split("#", 1)[0]
            if ("os.system(" in code or "time.sleep(" in code
                    or re.search(r"(?<![\w.])(sys\.)?exit\(", code)) and "app.exec_()" not in code:
                bad.append("%d: %s" % (n, line.strip()))
        self.assertEqual(bad, [])

    def test_dead_readsqualitycheck_is_deleted(self):
        self.assertFalse(os.path.exists(os.path.join(FOLDER, "readsQualityCheck.py")))


if __name__ == "__main__":
    unittest.main()
