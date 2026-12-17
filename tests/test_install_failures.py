"""install.sh says why an env failed, stops when going on can't help, and checks the free space first (#398).

On a cluster with a full home quota, every env failed with "Please check file src/installation.log", but
the log, in the same full folder, couldn't take conda's error either, and `df` showed plenty free. Now:

- conda's output is kept in memory as well as logged, and its last lines are shown for every failure;
- a full disk or quota, and no network, are recognised and named in plain words;
- a full disk isn't retried and stops the install; no network is retried once, then stops if it fails
  the same way; the envs not tried are listed as such, so a re-run picks them up;
- a fresh install first checks that `df` shows the space a fresh install needs at its peak (measured:
  8.6 GB, so 9 GB), and the manual gives the same number;
- a complete install deletes conda's downloaded package files (`conda clean --tarballs`).

Runs the real install.sh with the fake conda of test_install_updates_envs.
"""

import os
import re
import stat
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_install_updates_envs import ENVS, FAKE_CONDA, FAKE_WGET, REPO, ScratchInstall  # noqa: E402

QUOTA = ("InvalidArchiveError(\"Error with archive /x/src/miniforge/pkgs/pyqt-5.15.11-h0.conda.  You probably "
         "need to delete and re-download or re-create this file.  Message was:\\\\n\\\\nfailed with error: "
         "[Errno 122] Disk quota exceeded: '/x/src/miniforge/pkgs/pyqt-5.15.11-h0/lib'\")")
NO_SPACE = "OSError: [Errno 28] No space left on device: '/x/src/condaApp/lib/libQt5Core.so.5'"
NO_NETWORK = ("CondaHTTPError: HTTP 000 CONNECTION FAILED for url "
              "<https://conda.anaconda.org/conda-forge/linux-64/libzlib-1.3.2-hc0fcb76_4.conda>\\n"
              "An HTTP error occurred when trying to retrieve this URL.\\n"
              "HTTP errors are often intermittent, and a simple retry will get you on your way.")
PROXY = "ProxyError: Conda cannot proceed due to an error in your proxy configuration."

ORDER = ["app", "current", "tools", "spades", "legacy", "lofreq"]


def needed_gb():
    with open(os.path.join(REPO, "install.sh")) as fh:
        return int(re.search(r"^NEEDED_GB=(\d+)$", fh.read(), re.M).group(1))


class Failures(ScratchInstall):

    FULL = "The disk or your quota is full where GRACy is being installed"
    OFFLINE = "conda couldn't download GRACy's packages"

    def created(self, calls):
        return [c.split()[4] for c in calls if c.startswith("create")]

    def tail(self, out, n):
        return out.splitlines()[-n:]


class AFullDiskOrQuota(Failures):

    def test_is_named_with_the_folder_and_the_space_needed_and_conda_s_error_is_shown(self):
        self.creates_that("fail", "current", 2, saying=[QUOTA])
        out, _calls = self.install()
        self.assertIn("%s (%s): it needs about %d GB." % (self.FULL, self.root, needed_gb()), out)
        self.assertIn("[Errno 122] Disk quota exceeded", out)

    def test_is_not_retried_and_stops_the_install(self):
        self.creates_that("fail", "current", 2, saying=[QUOTA])
        out, calls = self.install()
        self.assertEqual(self.created(calls), ["./src/condaApp", "./src/condaCurrent"])
        self.assertNotIn("trying once more", out)
        reason = "the disk or your quota is full"
        self.assertEqual(self.tail(out, 8)[:6],
                         ["GRACy's installation is INCOMPLETE:", "  condaCurrent: not installed (%s)" % reason] +
                         ["  %s: not tried (%s)" % (ENVS[e][0], reason) for e in ORDER[2:]])
        self.assertEqual(self.exit, 1)
        self.assertFalse(os.path.exists(os.path.join(self.root, "src", "condaCurrent")))

    def test_no_space_left_on_device_is_the_same(self):
        self.creates_that("fail", "tools", 2, saying=[NO_SPACE])
        out, calls = self.install()
        self.assertIn(self.FULL, out)
        self.assertEqual(self.created(calls)[-1], "./src/condaTools")
        self.assertIn("  condaSpades: not tried (the disk or your quota is full)", out)

    def test_is_shown_even_when_the_log_cannot_be_written(self):
        self.write("src/installation.log", "")
        os.chmod(os.path.join(self.root, "src", "installation.log"), 0o444)
        self.creates_that("fail", "current", 2, saying=[QUOTA])
        out, _calls = self.install()
        self.assertIn(self.FULL, out)
        self.assertIn("[Errno 122] Disk quota exceeded", out)

    def test_a_rebuild_keeps_the_old_env_and_stops(self):
        self.all_installed()
        old = self.packages("current").replace("1.0-0", "0.9-0")
        self.installed("current", old)
        self.installed("tools", self.packages("tools").replace("1.0-0", "0.9-0"))
        self.creates_that("fail", "current", 2, saying=[QUOTA])
        out, calls = self.install()
        self.assertEqual(self.created(calls), ["./src/condaCurrent"])
        self.assertEqual(self.read("src/condaCurrent/conda-meta/packages"), old)
        self.assertIn("  condaCurrent: not rebuilt; the old version is kept (the disk or your quota is full)", out)
        self.assertIn("  condaTools: not tried (the disk or your quota is full)", out)
        self.assertIn("condaSpades env up to date", out)   # nothing to do, so not "not tried"

    def test_the_next_run_installs_what_was_not_tried(self):
        self.creates_that("fail", "current", 1, saying=[QUOTA])
        self.install()
        out, calls = self.install()
        self.assertEqual(self.created(calls), ["./src/" + ENVS[e][0] for e in ORDER[1:]])
        self.assertEqual((out.splitlines()[-1], self.exit), (self.COMPLETE, 0))

    COMPLETE = "GRACy is installed: every environment is up to date."


class NoNetwork(Failures):

    def test_is_retried_once_then_stops_the_install(self):
        self.creates_that("fail", "current", 2, saying=[NO_NETWORK, NO_NETWORK])
        out, calls = self.install()
        self.assertEqual(self.created(calls), ["./src/condaApp", "./src/condaCurrent", "./src/condaCurrent"])
        self.assertIn(self.OFFLINE, out)
        self.assertIn("HTTP 000 CONNECTION FAILED", out)
        self.assertIn("  condaCurrent: not installed (conda couldn't download)", out)
        self.assertIn("  condaLofreq: not tried (conda couldn't download)", out)
        self.assertEqual(self.exit, 1)

    def test_a_proxy_error_is_the_same(self):
        self.creates_that("fail", "current", 2, saying=[PROXY, PROXY])
        out, calls = self.install()
        self.assertIn(self.OFFLINE, out)
        self.assertEqual(len(self.created(calls)), 3)

    def test_a_retry_that_works_carries_on(self):
        self.creates_that("fail", "current", 1, saying=[NO_NETWORK])
        out, calls = self.install()
        self.assertIn("condaCurrent env failed to install; trying once more....", out)
        self.assertEqual(self.created(calls), ["./src/" + ENVS[e][0] for e in ORDER[:2]] +
                         ["./src/" + ENVS[e][0] for e in ORDER[1:]])
        self.assertEqual(self.exit, 0)

    def test_a_retry_that_fails_another_way_carries_on(self):
        self.creates_that("fail", "current", 2, saying=[NO_NETWORK, "Connection broken: IncompleteRead"])
        out, calls = self.install()
        self.assertIn("  condaCurrent: not installed", out)
        self.assertNotIn("not tried", out)
        self.assertIn("condaLofreq env successfully installed", out)


class AnyOtherFailure(Failures):

    def test_shows_conda_s_last_lines_and_carries_on_as_before(self):
        self.creates_that("fail", "current", 2, saying=["first try's error", "second try's error"])
        out, _calls = self.install()
        self.assertIn("first try's error", out)
        self.assertIn("second try's error", out)
        self.assertNotIn(self.FULL, out)
        self.assertNotIn(self.OFFLINE, out)
        self.assertIn("condaLofreq env successfully installed", out)
        self.assertIn("  condaCurrent: not installed", out)

    def test_the_last_line_points_above_as_well_as_to_the_log(self):
        self.creates_that("fail", "current", 2)
        out, _calls = self.install()
        self.assertEqual(out.splitlines()[-1],
                         "If the same part fails again, the reason is above and in src/installation.log.")


class FreeSpaceBeforeAFreshInstall(Failures):

    def fresh(self, free_kb):
        """No Miniforge yet, a wget that installs the fake one, and a df that shows `free_kb` free."""
        import shutil
        shutil.rmtree(os.path.join(self.root, "src", "miniforge"))
        os.chmod(self.write("stubs/wget", FAKE_WGET % {"root": self.root}), 0o755)
        self.write("miniforge_conda", FAKE_CONDA % {"log": self.log, "root": self.root})
        self.write_df(free_kb)
        return os.path.join(self.root, "stubs") + os.pathsep + os.environ["PATH"]

    def write_df(self, free_kb):
        df = ("#!/bin/bash\necho \"$*\" >> %s/df_calls\n"
              "echo 'Filesystem 1024-blocks Used Available Capacity Mounted on'\n"
              "echo '/dev/x 999999999 1 %d 1%% /'\n" % (self.root, free_kb))
        path = self.write("stubs/df", df)
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)

    def test_too_little_stops_before_anything_is_downloaded(self):
        path = self.fresh(2 * 1024 * 1024)
        out, calls = self.install(PATH=path)
        self.assertIn("Not enough free space where GRACy is being installed (%s): it needs about %d GB, "
                      "and 2.0 GB is free." % (self.root, needed_gb()), out)
        self.assertEqual(self.exit, 1)
        self.assertEqual(calls, [])
        self.assertFalse(os.path.exists(os.path.join(self.root, "wget_calls")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "src", "miniforge")))

    def test_enough_goes_ahead(self):
        path = self.fresh(needed_gb() * 1024 * 1024)
        out, _calls = self.install(PATH=path)
        self.assertNotIn("Not enough free space", out)
        self.assertEqual((out.splitlines()[-1], self.exit), (AFullDiskOrQuota.COMPLETE, 0))

    def test_a_re_run_does_not_check(self):
        self.all_installed()
        self.write_df(1024)
        path = os.path.join(self.root, "stubs") + os.pathsep + os.environ["PATH"]
        out, _calls = self.install(PATH=path)
        self.assertFalse(os.path.exists(os.path.join(self.root, "df_calls")))
        self.assertEqual(self.exit, 0, out)


class DownloadsAreDeletedOnceComplete(Failures):

    def test_a_complete_install_cleans_the_tarballs(self):
        out, calls = self.install()
        self.assertEqual(calls[-1], "clean --tarballs -y -q")
        self.assertEqual(self.exit, 0, out)

    def test_a_package_cache_of_one_s_own_is_left_alone(self):
        # CONDA_PKGS_DIRS points conda at a cache shared with other installs (CI keeps its downloads
        # there between runs): not GRACy's to empty.
        out, calls = self.install(CONDA_PKGS_DIRS=os.path.join(self.root, "shared-pkgs"))
        self.assertFalse([c for c in calls if c.startswith("clean")])
        self.assertEqual(self.exit, 0, out)

    def test_an_incomplete_one_keeps_them_for_the_retry(self):
        self.creates_that("fail", "current", 2)
        _out, calls = self.install()
        self.assertFalse([c for c in calls if c.startswith("clean")])


class TheManualGivesTheSameSpace(unittest.TestCase):

    def test_chapter_2_names_install_sh_s_number(self):
        with open(os.path.join(REPO, "docs", "manual", "02-installing.md")) as fh:
            text = fh.read()
        self.assertIn("**About %d GB of free disk space**" % needed_gb(), text)
        self.assertIn("it needs about %d GB" % needed_gb(), text)


if __name__ == "__main__":
    unittest.main()
