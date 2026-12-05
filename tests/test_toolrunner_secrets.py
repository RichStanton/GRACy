"""The runner keeps secrets out of everything it writes or raises (#50, ADR-0004 addendum).

ENA submission passes the user's password on curl's and webin-cli's command lines (`-u user:pw`,
`-password pw`). The runner logs every command in full (tools.log), puts the command and stderr tail
in ToolError (which reaches logFile, the FAILED marker and the summary). `ToolRunner(secrets=[...])`
replaces each secret with <hidden> in all of those, while the tool itself still gets the real value.
Real processes, no mocks (as test_toolrunner.py).
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_toolrunner import RunnerTestCase, toolrunner  # noqa: E402

SECRET = "s3cret-Pa55word"


class TestSecrets(RunnerTestCase):

    def _log(self):
        summary = open(os.path.join(self.work, "logFile.log"), "w")
        self.addCleanup(summary.close)
        return summary, toolrunner.SampleLog(summary, os.path.join(self.work, "tools.log"))

    def _files_text(self):
        out = ""
        for name in os.listdir(self.work):
            with open(os.path.join(self.work, name), errors="replace") as fh:
                out += fh.read()
        return out

    def test_tool_gets_the_secret_but_the_logs_dont(self):
        # echoes its arguments to stdout and stderr, as a chatty tool might
        self.inst.tool("conda", "echoer", 'echo "args: $*"; echo "err: $*" >&2')
        summary, log = self._log()
        runner = toolrunner.ToolRunner(self.inst.dir, tools={"echoer": ("conda", "echoer")}, log=log,
                                       secrets=[SECRET])
        out_path = os.path.join(self.work, "receipt")
        runner.run("echoer", "-u", "user:" + SECRET, stdout=out_path)
        with open(out_path) as fh:
            self.assertEqual(fh.read(), "args: -u user:%s\n" % SECRET)   # the tool got the real value
        os.remove(out_path)   # the tool's own output file is the tool's business, not the log's
        summary.flush()
        text = self._files_text()
        self.assertNotIn(SECRET, text)
        self.assertIn("-u user:<hidden>", text)

    def test_captured_stdout_is_returned_unchanged(self):
        self.inst.tool("conda", "echoer", 'echo "$*"')
        runner = toolrunner.ToolRunner(self.inst.dir, tools={"echoer": ("conda", "echoer")}, secrets=[SECRET])
        self.assertEqual(runner.run("echoer", SECRET), SECRET + "\n")

    def test_failure_error_and_logs_hide_the_secret(self):
        self.inst.tool("conda", "failer", 'echo "bad password $2" >&2; exit 3')
        summary, log = self._log()
        runner = toolrunner.ToolRunner(self.inst.dir, tools={"failer": ("conda", "failer")}, log=log,
                                       secrets=[SECRET])
        with self.assertRaises(toolrunner.ToolError) as cm:
            runner.run("failer", "-password", SECRET)
        exc = cm.exception
        self.assertNotIn(SECRET, str(exc))
        self.assertNotIn(SECRET, " ".join(exc.command))
        self.assertNotIn(SECRET, exc.stderr_tail)
        self.assertIn("<hidden>", " ".join(exc.command))
        summary.flush()
        self.assertNotIn(SECRET, self._files_text())

    def test_missing_binary_error_hides_the_secret(self):
        runner = toolrunner.ToolRunner(self.inst.dir, tools={"ghost": ("conda", "ghost")}, secrets=[SECRET])
        with self.assertRaises(toolrunner.ToolError) as cm:
            runner.run("ghost", SECRET)
        self.assertNotIn(SECRET, str(cm.exception))

    def test_empty_secrets_are_ignored(self):
        self.inst.tool("conda", "echoer", 'echo "$*" >&2')
        summary, log = self._log()
        runner = toolrunner.ToolRunner(self.inst.dir, tools={"echoer": ("conda", "echoer")}, log=log,
                                       secrets=["", None])
        runner.run("echoer", "plain")
        summary.flush()
        self.assertIn("echoer plain", self._files_text())


if __name__ == "__main__":
    unittest.main()
