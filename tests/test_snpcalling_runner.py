"""SNP calling runs its tools through the command runner (#48, ADR-0004).

SourceGuard: no os.system(), exit() or time.sleep() left in snpCallingQt.py or its helper
utils/trimPolyN.py (whose `mv`s could fail silently). No deps.
"""

import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDER = os.path.join(REPO, "src", "scripts", "snpCalling")


class SourceGuard(unittest.TestCase):

    def test_no_os_system_exit_or_sleep(self):
        for rel in ("snpCallingQt.py", os.path.join("utils", "trimPolyN.py")):
            bad = []
            for n, line in enumerate(open(os.path.join(FOLDER, rel)).read().split("\n"), 1):
                code = line.split("#", 1)[0]
                if ("os.system(" in code or "time.sleep(" in code
                        or re.search(r"(?<![\w.])(sys\.)?exit\(", code)) and "app.exec_()" not in code:
                    bad.append("%d: %s" % (n, line.strip()))
            self.assertEqual(bad, [], rel)


if __name__ == "__main__":
    unittest.main()
