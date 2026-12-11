"""Annotation runs its tools through the command runner (#49, ADR-0004).

- SourceGuard: no os.system(), exit() or the old flush-wait time.sleep() left in annotationQt.py, the
  pipeline it calls (utils/annotationpipeline.py, since #136) or its live helper lncRNA_annotation.py.
  No deps.
- HelperFailsLoudly: a tool failure inside lncRNA_annotation.py exits the helper non-zero, so the
  module's runner.run("python3", helper, ...) raises (ADR-0004 decision 7). Needs the app and current envs.
"""

import os
import re
import shutil
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = [os.path.join(REPO, "src", "scripts", "annotation", f) for f in ("annotationQt.py", "lncRNA_annotation.py")]
FILES.append(os.path.join(REPO, "src", "scripts", "utils", "annotationpipeline.py"))   # the steps, since #136
PYTHON = os.path.join(REPO, "src", "condaApp", "bin", "python")
MAKEBLASTDB = os.path.join(REPO, "src", "condaCurrent", "bin", "makeblastdb")   # blast 2.17.0 (#199)


class SourceGuard(unittest.TestCase):

    def test_no_os_system_exit_or_sleep(self):
        for path in FILES:
            bad = []
            for n, line in enumerate(open(path).read().split("\n"), 1):
                code = line.split("#", 1)[0]
                if ("os.system(" in code or "time.sleep(" in code
                        or re.search(r"(?<![\w.])(sys\.)?exit\(", code)) and "app.exec_()" not in code:
                    bad.append("%d: %s" % (n, line.strip()))
            self.assertEqual(bad, [], os.path.basename(path))


@unittest.skipUnless(os.path.isfile(PYTHON) and os.path.isfile(MAKEBLASTDB), "src/condaApp's python or src/condaCurrent's makeblastdb not installed")
class HelperFailsLoudly(unittest.TestCase):

    def test_makeblastdb_failure_exits_the_helper_non_zero(self):
        d = tempfile.mkdtemp(prefix="lnc_")
        self.addCleanup(shutil.rmtree, d)
        # Empty: Biopython parses it (no records) and makeblastdb rejects it. Not the smoke test's
        # broken.fasta, which Biopython 1.87 on refuses before makeblastdb runs; in the pipeline
        # annotation's check_genome refuses both first (#225).
        genome = os.path.join(d, "empty.fasta")
        open(genome, "w").close()
        proc = subprocess.run(
            [PYTHON, os.path.join(REPO, "src", "scripts", "annotation", "lncRNA_annotation.py"),
             "-f", os.path.join(REPO, "src", "scripts", "annotation", "proteinDB", "lncRNAs.fasta"),
             "-i", genome, "-o", "lnc", "-d", REPO + "/"],
            cwd=d, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("makeblastdb", proc.stderr)


if __name__ == "__main__":
    unittest.main()
