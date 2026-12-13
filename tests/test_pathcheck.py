"""The characters the tools can't handle in an output folder's path or a sample's name
(src/scripts/utils/pathcheck.py), #284. The lists themselves are checked against the real tools in
test_path_characters.py.
"""

import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import pathcheck  # noqa: E402


class TheLists(unittest.TestCase):

    def refused(self, tools):
        every = [chr(n) for n in range(32, 127)] + ["\t", "\n", "é", "中"]
        return "".join(c for c in every if pathcheck.folder_problem("/data/x%sy" % c, tools))

    def test_assembly(self):
        self.assertEqual(self.refused(pathcheck.ASSEMBLY), " \"$&'()*:;<>?\\`|\t\né中")

    def test_annotation_refuses_only_what_blast_cant_handle(self):
        self.assertEqual(self.refused(pathcheck.ANNOTATION), " \":\\")


    def test_assembly_refuses_everything_annotation_does(self):
        # run_pipeline.py runs both in one output folder, and checks it against assembly's list only.
        self.assertLess(set(self.refused(pathcheck.ANNOTATION)), set(self.refused(pathcheck.ASSEMBLY)))


class TheMessage(unittest.TestCase):

    def message(self, folder, tools=pathcheck.ASSEMBLY):
        return pathcheck.folder_problem(folder, tools)

    def test_nothing_wrong(self):
        self.assertIsNone(self.message("/data/run_1.b-c+d,e=f#g"))

    def test_one_character(self):
        self.assertEqual(self.message("/data/my run"),
                         "The output folder's path contains a space, which the assembly tools can't handle. "
                         "Choose a folder whose path doesn't: /data/my run")

    def test_two_characters_each_named_once(self):
        self.assertEqual(self.message("/data/Smith & Jones"),
                         "The output folder's path contains a space and \"&\", which the assembly tools can't "
                         "handle. Choose a folder whose path has neither: /data/Smith & Jones")

    def test_three_or_more(self):
        self.assertEqual(self.message("/data/a b (1)"),
                         "The output folder's path contains a space, \"(\" and \")\", which the assembly tools "
                         "can't handle. Choose a folder whose path has none of them: /data/a b (1)")

    def test_characters_hard_to_see_in_quotes_are_named(self):
        message = self.message("/data/a'b\"c`d\\e\tf\ng")
        self.assertIn("an apostrophe ('), a double quote (\"), a backtick (`), a backslash (\\), a tab and "
                      "a line break", message)
        self.assertEqual(message.count("\n"), 0)   # one line, whatever the path holds

    def test_a_name_that_isnt_valid_text_can_still_be_printed(self):
        os.fsencode(self.message("/data/caf\udce9")).decode("utf-8")

    def test_annotation_names_its_own_tools(self):
        self.assertIn("which the annotation tools can't handle", self.message("/data/a b", pathcheck.ANNOTATION))


class TheRealFolderCounts(unittest.TestCase):
    """The tools work from the folder's real path, whatever links lead to it."""

    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)

    def link(self, name, target):
        os.mkdir(os.path.join(self.dir, target))
        os.symlink(os.path.join(self.dir, target), os.path.join(self.dir, name))
        return os.path.join(self.dir, name)

    def test_a_plain_link_to_a_folder_with_a_space(self):
        message = pathcheck.folder_problem(self.link("plain", "my run"), pathcheck.ASSEMBLY)
        self.assertIn("contains a space", message)
        self.assertTrue(message.endswith(": " + os.path.join(self.dir, "my run")), message)

    def test_a_relative_path_counts_the_folder_its_in(self):
        os.mkdir(os.path.join(self.dir, "my run"))
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(os.path.join(self.dir, "my run"))
        self.assertIn("contains a space", pathcheck.folder_problem("out", pathcheck.ASSEMBLY))


if __name__ == "__main__":
    unittest.main()
