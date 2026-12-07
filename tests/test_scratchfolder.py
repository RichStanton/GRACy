"""`src/scripts/utils/scratchfolder.py`: a fresh scratch folder for one batch (#144).

A module's pipeline writes and deletes its temporary files in its scratch folder; it must never be a
folder holding the user's own files, such as the one GRACy was started from. Stdlib only, so these run
in CI.
"""

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import scratchfolder  # noqa: E402


class Fresh(unittest.TestCase):

    def setUp(self):
        self.batch_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.batch_dir))

    def test_it_is_a_new_hidden_empty_folder_inside_the_batch_folder(self):
        with scratchfolder.fresh(str(self.batch_dir), "readsfiltering") as path:
            path = Path(path)
            self.assertTrue(path.is_dir())
            self.assertEqual(path.parent, self.batch_dir)
            self.assertTrue(path.name.startswith(".scratch_readsfiltering_"), path.name)
            self.assertEqual(list(path.iterdir()), [])

    def test_it_is_removed_afterwards_with_what_was_written_there(self):
        with scratchfolder.fresh(str(self.batch_dir), "readsfiltering") as path:
            (Path(path) / "tempReads_140875_1.fastq").write_text("@r\nACGT\n+\nIIII\n")
            os.mkdir(os.path.join(path, "sub"))
        self.assertFalse(os.path.exists(path))
        self.assertEqual(list(self.batch_dir.iterdir()), [])

    def test_it_is_removed_when_the_body_raises(self):
        with self.assertRaises(RuntimeError):
            with scratchfolder.fresh(str(self.batch_dir), "readsfiltering") as path:
                (Path(path) / "half_done.bam").write_text("x")
                raise RuntimeError("boom")
        self.assertFalse(os.path.exists(path))

    def test_two_batches_get_different_folders(self):
        with scratchfolder.fresh(str(self.batch_dir), "readsfiltering") as one:
            with scratchfolder.fresh(str(self.batch_dir), "readsfiltering") as two:
                self.assertNotEqual(one, two)

    def test_the_module_names_the_folder(self):
        with scratchfolder.fresh(str(self.batch_dir), "genotyping") as path:
            self.assertTrue(os.path.basename(path).startswith(".scratch_genotyping_"))

    def test_the_batch_folder_is_made_if_needed_and_the_path_is_absolute(self):
        # The window's output folder may not exist yet, and may be relative to the current folder;
        # the pipeline changes into the scratch folder, so it's given absolute.
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(str(self.batch_dir))
        with scratchfolder.fresh("results/new", "readsfiltering") as path:
            self.assertTrue(os.path.isabs(path))
            self.assertEqual(Path(path).parent, self.batch_dir / "results" / "new")
        self.assertEqual(list((self.batch_dir / "results" / "new").iterdir()), [])

    def test_a_folder_already_gone_is_not_an_error(self):
        with scratchfolder.fresh(str(self.batch_dir), "readsfiltering") as path:
            shutil.rmtree(path)


if __name__ == "__main__":
    unittest.main()
