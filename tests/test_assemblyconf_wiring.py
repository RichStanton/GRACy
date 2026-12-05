"""The assembly module reads its confs through assemblyconf, all of them before any sample runs (#15).

Source-level (assemblyQt.py can't be imported without PyQt5 and its module globals). Before #15
assembleSample read the conf line by line as each stage started, so a reordered line shifted every
field. Now performAssembly loads every selected conf with load_all first; if any is invalid it shows
one dialog listing every problem and runs nothing. The loader's rules are tested in
test_assemblyconf.py; the dialog is checked by hand (#15).
"""

import os
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSEMBLY = os.path.join(REPO, "src", "scripts", "assembly", "assemblyQt.py")


def source():
    with open(ASSEMBLY) as fh:
        return fh.read()


class AssemblyConfWiring(unittest.TestCase):

    def test_the_conf_is_not_read_by_line_position(self):
        src = source()
        self.assertNotIn("confFile.readline()", src)
        self.assertNotIn("confFile = open(", src)

    def test_every_conf_is_loaded_before_any_sample_runs(self):
        src = source()
        self.assertTrue("import assemblyconf" in src, "missing: import assemblyconf")
        load = src.index("configs = assemblyconf.load_all(self.confFiles)")
        self.assertLess(load, src.index("for cFile, config in zip(self.confFiles, configs):"))

    def test_an_invalid_batch_shows_the_problems_and_runs_nothing(self):
        src = source()
        handler = src.index("except assemblyconf.ConfigError as exc:")
        body = src[handler:src.index("for cFile, config in zip(", handler)]
        self.assertIn("exc.problems", body)
        self.assertIn("msg.exec_()", body)
        self.assertIn("return", body)

    def test_each_sample_runs_from_its_loaded_config(self):
        src = source()
        self.assertTrue("def assembleSample(cFile, config, ctx):" in src, "missing: def assembleSample(cFile, config, ctx):")
        self.assertTrue("assembleSample(cFile, config, ctx)" in src, "missing: assembleSample(cFile, config, ctx)")


if __name__ == "__main__":
    unittest.main()
