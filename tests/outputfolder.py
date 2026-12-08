"""The output folder in genotyping's, SNP calling's, annotation's and ENA submission's (#163) windows (#150): the same tests for
each.

Each window's test file mixes `ChoosingTheOutputFolder` into its own `WindowTestCase` (whose current
folder is a fresh temporary one: the folder GRACy was started from) and sets `window` (the loaded
module) and `FOLDER_METHOD` (what the output folder button calls), and defines `pick_inputs()` (every
input but the folder) and `press_run_button()`.
"""

import os


class ChoosingTheOutputFolder:

    window = None
    FOLDER_METHOD = "selectOutputFolder"

    def pick_inputs(self):
        raise NotImplementedError

    def press_run_button(self):
        raise NotImplementedError

    def choose_folder(self, returned):
        """Press the output folder button; the folder dialog returns `returned` ("" if cancelled)."""
        dialog = self.window.QFileDialog
        old = dialog.getExistingDirectory
        dialog.getExistingDirectory = staticmethod(lambda *a, **k: returned)
        self.addCleanup(setattr, dialog, "getExistingDirectory", old)
        getattr(self.ui, self.FOLDER_METHOD)()

    def test_the_entry_starts_empty_with_a_placeholder(self):
        self.assertEqual(self.ui.outputFolderEntry.text(), "")
        self.assertEqual(self.ui.outputFolderEntry.placeholderText(), "No folder selected")

    def test_running_without_a_folder_warns_and_creates_nothing(self):
        # Before: genotyping wrote to a folder called "No folder selected"; SNP calling and
        # annotation wrote to the folder GRACy was started from.
        self.pick_inputs()
        self.press_run_button()
        self.assertEqual(self.calls, [])
        self.assertIsNone(self.ui.batch)
        self.assertEqual([d[2] for d in self.dialogs], ["An output folder should be selected."])
        self.assertEqual(os.listdir("."), [])

    def test_a_blank_entry_is_no_folder(self):
        self.pick_inputs()
        self.ui.outputFolderEntry.setText("   ")
        self.press_run_button()
        self.assertEqual(self.calls, [])
        self.assertEqual([d[2] for d in self.dialogs], ["An output folder should be selected."])

    def test_a_cancelled_dialog_keeps_the_chosen_folder(self):
        self.choose_folder("/data/results")
        self.choose_folder("")
        self.assertEqual(self.ui.outputFolderEntry.text(), "/data/results")

