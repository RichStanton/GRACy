"""The assembly module reads its confs through assemblyconf, all of them before any sample runs (#15).

Source-level (assemblyQt.py can't be imported without PyQt5). Before #15 assembleSample read the
conf line by line as each stage started, so a reordered line shifted every field. Now
performAssembly loads every selected conf with load_all first; if any is invalid it shows one dialog
listing every problem and runs nothing. Since #14 the samples run in the headless pipeline
(assemblypipeline.py), each from its loaded config. The loader's rules are tested in
test_assemblyconf.py; the dialog is also checked by driving the window (test_assembly_window.py).
"""

import os
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSEMBLY = os.path.join(REPO, "src", "scripts", "assembly", "assemblyQt.py")
PIPELINE = os.path.join(REPO, "src", "scripts", "utils", "assemblypipeline.py")


def source(path=ASSEMBLY):
    with open(path) as fh:
        return fh.read()


class AssemblyConfWiring(unittest.TestCase):

    def test_the_conf_is_not_read_by_line_position(self):
        for path in (ASSEMBLY, PIPELINE):
            with self.subTest(path=os.path.basename(path)):
                src = source(path)
                self.assertNotIn("confFile.readline()", src)
                self.assertNotIn("confFile = open(", src)

    def test_every_conf_is_loaded_before_any_sample_runs(self):
        src = source()
        self.assertTrue("import assemblyconf" in src, "missing: import assemblyconf")
        load = src.index("configs = assemblyconf.load_all(self.confFiles)")
        self.assertLess(load, src.index("assemblypipeline.assemble_batch(configs,"))

    def test_an_invalid_batch_shows_the_problems_and_runs_nothing(self):
        src = source()
        handler = src.index("except assemblyconf.ConfigError as exc:")
        body = src[handler:src.index("assemblypipeline.assemble_batch(", handler)]
        self.assertIn("exc.problems", body)
        self.assertIn("msg.exec_()", body)
        self.assertIn("return", body)

    def test_each_sample_runs_from_its_loaded_config(self):
        src = source(PIPELINE)
        batch_loop = src[src.index("def assemble_batch("):]
        self.assertIn("for config in configs:", batch_loop)
        self.assertIn("assemble_one(config, settings, log)", batch_loop)
        one = src[src.index("def assemble_one("):src.index("def assemble_batch(")]   # since #234
        self.assertIn("_run_sample(config, settings, log, ctx)", one)
        self.assertNotIn("config.project_name =", src)   # nothing rewrites the loaded config


if __name__ == "__main__":
    unittest.main()
