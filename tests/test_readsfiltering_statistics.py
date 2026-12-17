"""Reads filtering's Merlin statistics say which reads they describe (#76).

The "original reads" rows used to align the reads left after host removal and trimming. Now the
original reads are aligned before any filtering, the filtered reads get their own rows, labelled
with the steps that ran, and each mapping percentage divides by the aligned reads' own count.

- FilteredReadsLabel: the label for each combination of steps. Needs the app env's interpreter (src/condaApp)
  (the module imports PyQt5/matplotlib); skipped otherwise.
- SourceGuard: one Merlin-alignment helper, called for the original reads before host removal,
  then for the filtered and the deduplicated reads, each with its own read count. No deps.
"""

import importlib.util
import os
import sys
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULE_PATH = os.path.join(REPO, "src", "scripts", "utils", "readsfilteringpipeline.py")  # moved from the window (#133)
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))


def _load():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("readsFilteringQt_stats", MODULE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


try:
    module = _load()
    _IMPORT_ERR = None
except Exception as exc:  # heavy deps absent outside the app env (src/condaApp)
    module, _IMPORT_ERR = None, exc


@unittest.skipUnless(module is not None, "readsFilteringQt not importable: %s" % _IMPORT_ERR)
class FilteredReadsLabel(unittest.TestCase):

    def test_names_the_steps_that_ran(self):
        self.assertEqual(module.filtered_reads_label(True, True), "reads after host reads removal and adaptor trimming")
        self.assertEqual(module.filtered_reads_label(True, False), "reads after host reads removal")
        self.assertEqual(module.filtered_reads_label(False, True), "reads after adaptor trimming")
        self.assertIsNone(module.filtered_reads_label(False, False))   # would repeat the original rows


class SourceGuard(unittest.TestCase):

    def setUp(self):
        self.src = open(MODULE_PATH).read()

    def test_one_merlin_alignment_helper(self):
        self.assertEqual(len(re.findall(r'"data/merlinReference/hcmv"', self.src)), 1)

    def test_each_alignment_uses_its_own_reads_and_count(self):
        # #161: the steps' shared names are s.<name>.
        calls = [c.replace(" ", "") for c in re.findall(r"_merlin_statistics\(([^)]*)\)", self.src)]
        self.assertEqual(calls, [
            "s,reads1,reads2,plotName,readsNumber,description,plot",
            's,"tempReads_140875_1.fastq","tempReads_140875_2.fastq",s.prefix,s.originalReadsNumber,"originalreads",'
            'plot=s.filteredReadsisNoneandnots.settings.deduplication',
            's,"tempReads_140875_1.fastq","tempReads_140875_2.fastq",s.prefix+s.suffixCode,s.filteredReadsNumber,s.filteredReads,'
            'plot=nots.settings.deduplication',
            's,s.dedupFileName1,s.dedupFileName2,s.prefix+s.suffixCode+"_dd",s.dedupReadsNumber,"deduplicatedreads",plot=True'])
        # #400: only the most-filtered reads are plotted.

    def test_original_reads_are_aligned_before_host_removal(self):
        self.assertLess(self.src.index("originalReadsNumber, \"original reads\", plot="),
                        self.src.index('ctx.stage = "host removal"'))


if __name__ == "__main__":
    unittest.main()
