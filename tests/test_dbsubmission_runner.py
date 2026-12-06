"""ENA submission on the command runner (#50), with #90 folded in.

- Helpers (src/scripts/dbsubmission/utils/enasubmit.py, stdlib only): the module's receipt parsing,
  unchanged; `sed -i '/Processed/d'` + `sed -i '/^$/d'` replaced in Python (compared with real sed);
  `ln -s` replaced; the drop-box URL.
- SourceGuard: no os.system, no stdin reads (#90), no exit(); curl and webin-cli go through the
  runner with the password registered as a secret; per-sample failover + batch summary.
The end-to-end check is the #70 smoke test (tests/harness/smoke_dbsubmission.sh), which never
contacts ENA.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "dbsubmission", "utils"))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
MODULE = os.path.join(REPO, "src", "scripts", "utils", "dbsubmissionpipeline.py")   # the steps, since #137
WINDOW = os.path.join(REPO, "src", "scripts", "dbsubmission", "dbsubmissionQt.py")

import enasubmit  # noqa: E402
import toolrunner  # noqa: E402


class TempDir(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="enasubmit_")
        self.addCleanup(shutil.rmtree, self.d)

    def write(self, name, text):
        path = os.path.join(self.d, name)
        with open(path, "w", newline="") as fh:
            fh.write(text)
        return path


class ReceiptAccession(TempDir):

    def test_first_quoted_item_holding_a_needle(self):
        path = self.write("r", '<?xml version="1.0"?>\n<RECEIPT success="true">\n'
                               '<PROJECT accession="PRJEB12345" alias="x"/>\n<X a="PRJEB99999"/>\n')
        self.assertEqual(enasubmit.receipt_accession(path, ["PRJE"]), "PRJEB12345")

    def test_stops_at_the_first_empty_line_like_the_module(self):
        path = self.write("r", '<RECEIPT>\n\n<SAMPLE accession="ERS1"/>\n')
        self.assertIsNone(enasubmit.receipt_accession(path, ["ERS", "SRS", "DRS"]))

    def test_none_when_absent(self):
        path = self.write("r", "<html>401 Unauthorized</html>\n")
        self.assertIsNone(enasubmit.receipt_accession(path, ["PRJE"]))


class WebinAccessions(TempDir):

    def test_last_run_and_experiment_win_and_error_words_are_not_runs(self):
        path = self.write("r", "INFO : ERROR-free\nINFO : experiment ERX1 run ERR1\nINFO : run SRR2 ERRORS\n")
        self.assertEqual(enasubmit.webin_accessions(path), ("SRR2", "ERX1"))

    def test_nothing_found_is_empty(self):
        path = self.write("r", "ERROR : The submission has failed.\n")
        self.assertEqual(enasubmit.webin_accessions(path), ("", ""))

    def test_stops_at_a_blank_line(self):
        path = self.write("r", "INFO : a\n   \nINFO : run ERR9\n")
        self.assertEqual(enasubmit.webin_accessions(path), ("", ""))


@unittest.skipUnless(shutil.which("sed"), "sed not installed")
class CleanReceiptMatchesSed(TempDir):

    CASES = [
        "INFO : v\n\nINFO : Processed 250 read(s)\nINFO : run ERR1\n",
        "no newline at end",
        "Processed\n\n\nkeep\n",
        "\n",
        "",
        "  \nline with Processed inside\n\r\nend\n",
        "last empty\n\n",
    ]

    def test_same_as_the_two_sed_calls(self):
        for i, text in enumerate(self.CASES):
            with self.subTest(case=text):
                ours = self.write("ours%d" % i, text)
                theirs = self.write("sed%d" % i, text)
                subprocess.run(["sed", "-i", "/Processed/d", theirs], check=True)
                subprocess.run(["sed", "-i", "/^$/d", theirs], check=True)
                enasubmit.clean_webin_receipt(ours)
                with open(ours, "rb") as a, open(theirs, "rb") as b:
                    self.assertEqual(a.read(), b.read())


class SymlinkInput(TempDir):

    def test_links_like_ln_s_even_to_a_missing_file(self):
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        os.makedirs(os.path.join(self.d, "in"))
        os.makedirs(os.path.join(self.d, "work"))
        open(os.path.join(self.d, "in", "a_1.fastq.gz"), "w").close()
        os.chdir(os.path.join(self.d, "work"))
        enasubmit.symlink_input(os.path.join(self.d, "in"), "a_1.fastq.gz")
        enasubmit.symlink_input(os.path.join(self.d, "in"), "missing_1.fastq.gz")   # ln -s makes it dangling
        self.assertEqual(os.readlink("a_1.fastq.gz"), os.path.join(self.d, "in") + "/a_1.fastq.gz")
        self.assertTrue(os.path.islink("missing_1.fastq.gz"))

    def test_an_old_link_is_replaced_a_real_file_is_kept(self):
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        os.chdir(self.d)
        os.symlink("/old/place/a_1.fastq.gz", "a_1.fastq.gz")
        enasubmit.symlink_input("/new/place", "a_1.fastq.gz")
        self.assertEqual(os.readlink("a_1.fastq.gz"), "/new/place/a_1.fastq.gz")
        self.write("b_1.fastq.gz", "real reads")
        enasubmit.symlink_input("/new/place", "b_1.fastq.gz")
        self.assertFalse(os.path.islink("b_1.fastq.gz"))


class ReceiptTail(TempDir):

    def test_last_lines_with_the_secret_hidden(self):
        path = self.write("r", "".join("line %d\n" % i for i in range(30)) + "ERROR : bad pw s3cret\n")
        tail = enasubmit.receipt_tail(path, "s3cret", lines=3)
        self.assertEqual(tail, "line 28\nline 29\nERROR : bad pw <hidden>")
        self.assertEqual(enasubmit.receipt_tail(os.path.join(self.d, "missing"), "x"), "")


class Urls(unittest.TestCase):

    def test_test_and_live_drop_box(self):
        self.assertEqual(enasubmit.dropbox_url(True), "https://wwwdev.ebi.ac.uk/ena/submit/drop-box/submit/")
        self.assertEqual(enasubmit.dropbox_url(False), "https://www.ebi.ac.uk/ena/submit/drop-box/submit/")


class SourceGuard(unittest.TestCase):

    def setUp(self):
        with open(MODULE) as fh:
            self.lines = [l for l in fh.read().splitlines() if not l.lstrip().startswith("#")]
        self.src = "\n".join(self.lines)

    def test_no_shell_no_stdin_no_exit(self):
        with open(WINDOW) as fh:   # the window too, which held the steps before #137
            window = [l for l in fh.read().splitlines() if not l.lstrip().startswith("#")]
        for lines in (self.lines, window):
            self.assertEqual([l for l in lines if "os.system" in l], [])
            self.assertEqual([l for l in lines if "stdin" in l], [])            # #90
            self.assertEqual([l for l in lines if re.search(r"(?<![\w.])exit\(", l) and "app.exec_()" not in l], [])

    def test_tools_go_through_the_runner_with_the_password_hidden(self):
        self.assertEqual(len(re.findall(r'runner\.run\("curl"', self.src)), 2)   # project, sample
        self.assertEqual(len(re.findall(r'runner\.run\("java"', self.src)), 1)   # webin-cli, -test or not
        runners = [l for l in self.lines if "ToolRunner(" in l and "import" not in l]
        self.assertEqual(len(runners), 2)                                        # project, per sample
        for args in runners:
            self.assertIn("secrets=[password])", args.replace(" ", ""))

    def test_per_sample_failover_and_summary(self):
        self.assertIn("batch.record_failure(ctx, exc", self.src)
        self.assertIn("batch.write_summary(workingDirectory, results)", self.src)
        self.assertIn('ctx.marker_name = sampleName+"_FAILED"', self.src)

    def test_sample_accession_set_only_from_the_matching_row_91(self):
        # #91: it was set on every reads-table row before the `if sampleAlias == sampleName:` test, so
        # with existing samples the last row's accession won. It must be inside that block.
        lines = self.src.splitlines()
        i = next(n for n, l in enumerate(lines) if "sampleAccession[sampleName] = sampleAccessionField" in l)
        match = max(n for n, l in enumerate(lines[:i]) if "if sampleAlias == sampleName:" in l)
        indent = lambda l: len(l) - len(l.lstrip("\t"))
        self.assertGreater(indent(lines[i]), indent(lines[match]))
        self.assertTrue(all(indent(l) > indent(lines[match]) for l in lines[match + 1:i] if l.strip()))

    def test_curl_is_a_bundled_tool(self):
        self.assertEqual(toolrunner.ToolRunner("/x/").argv("curl"), ["/x/src/conda/bin/curl"])


if __name__ == "__main__":
    unittest.main()
