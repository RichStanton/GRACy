"""verify_install.sh checks every env install.sh installs against its lock (#61).

It listed the five envs #193 made; condaLofreq (#198) was installed but never checked. The list in
verify_install.sh must name each `<env>:<folder>` of install.sh's ENVS. A text check: no conda needed.
"""

import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(REPO, *parts)) as fh:
        return fh.read()


class VerifyInstallChecksEveryEnv(unittest.TestCase):

    def test_each_installed_env_is_checked_against_its_lock(self):
        envs = re.search(r'^ENVS="([^"]*)"', read("install.sh"), re.M).group(1).split()
        checked = re.search(r"^for spec in ([^;]*); do", read("tests", "harness", "verify_install.sh"), re.M).group(1).split()
        self.assertEqual(sorted(checked), sorted(e.rsplit(":", 1)[0] for e in envs))


if __name__ == "__main__":
    unittest.main()
