"""Choosing the read files in a read module's window (#145): the same tests for all four windows.

Each window's test file mixes `SelectingFiles` into its own `WindowTestCase` and sets `window` (the
loaded module) and `GZ` (ENA submission takes gzipped reads). The file dialog is patched to return
the chosen paths; `selectFiles` is what its button calls.
"""


class SelectingFiles:

    window = None   # the loaded window module
    GZ = False

    def choose(self, *names):
        """What the file dialog returns when these files (in /r/) are picked, in this order."""
        ext = ".fastq.gz" if self.GZ else ".fastq"
        paths = ["/r/%s%s" % (n, ext) for n in names]
        self.patch_dialog(paths)
        self.ui.selectFiles()
        return paths

    def patch_dialog(self, paths):
        dialog = self.window.QFileDialog
        old = dialog.getOpenFileNames
        dialog.getOpenFileNames = staticmethod(lambda *a, **k: (list(paths), ""))
        self.addCleanup(setattr, dialog, "getOpenFileNames", old)

    def samples_shown(self):
        return self.ui.selectedFilesArea.toPlainText().split("\n") if self.ui.selectedFilesArea.toPlainText() else []

    def test_a_shuffled_good_selection_pairs_by_name(self):
        b2, a1, b1, a2 = self.choose("b_2", "a_1", "b_1", "a_2")
        self.assertEqual(self.ui.onlyfiles, [(a1, a2), (b1, b2)])
        self.assertEqual(self.samples_shown(), ["a", "b"])
        self.assertEqual(self.dialogs, [])

    def test_a_stray_read_1_refuses_the_whole_selection(self):
        # Today neighbours pair by position: (b_1, c_1) is accepted and c_2 is dropped, silently.
        self.choose("a_1", "a_2")
        self.assertEqual(len(self.ui.onlyfiles), 1)
        self.choose("a_1", "a_2", "b_1", "c_1", "c_2")
        self.assertEqual(self.ui.onlyfiles, [])
        self.assertEqual(self.samples_shown(), [])
        self.assertEqual(len(self.dialogs), 1)
        icon, title, text, detail = self.dialogs[0]
        self.assertEqual((icon, title, text),
                         (self.window.QMessageBox.Warning, "Warning", "Some of the selected files couldn't be paired"))
        self.assertIn("b_1.fastq", detail)
        self.assertNotIn("c_1", detail.split("Accepted names")[0])
