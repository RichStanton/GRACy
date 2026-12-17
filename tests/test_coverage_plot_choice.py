"""Reads filtering draws one coverage plot per sample, of the most-filtered reads (#400), with the real tools.

Every read set the tasks make is still aligned to Merlin and keeps its summary rows; only the most-filtered
reads (deduplicated if that ran, else host-removed and/or trimmed, else the reads as given) get a plot, named
after them. If they have no HCMV reads there is no plot, whatever an earlier set had, and the log says so for
them alone. The fixture (a "host" holding part of Merlin, and reads from it) is test_no_hcmv_reads'.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_no_hcmv_reads  # noqa: E402
from test_no_hcmv_reads import MISSING, NO_HCMV, WithTools, merlin, pairs_from  # noqa: E402

FORMATS = ("eps", "pdf", "png", "svg")


@unittest.skipIf(MISSING, "tools not installed: %s" % ", ".join(MISSING))
class OnePlot(WithTools):

    filter = test_no_hcmv_reads.ReadsFiltering.filter   # its method only: its tests run in that file

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.kept_pairs = pairs_from(merlin()[20000:30000], 40, "hcmv2")   # not in the host: host removal keeps them

    def plots(self):
        return sorted(name for name in os.listdir(self.out) if "_covPlot." in name)

    def test_each_set_of_tasks_plots_its_most_filtered_reads(self):
        cases = (
            (dict(host_removal=True, trimming=True, deduplication=True), "s_nh_tr_dd"),
            (dict(host_removal=True, trimming=True, deduplication=False), "s_nh_tr"),
            (dict(host_removal=False, trimming=True, deduplication=False), "s_tr"),
            (dict(host_removal=False, trimming=False, deduplication=True), "s_dd"),
            (dict(host_removal=False, trimming=False, deduplication=False), "s"),
        )
        for tasks, plotted in cases:
            with self.subTest(**tasks):
                for name in os.listdir(self.out) if os.path.isdir(self.out) else ():
                    os.remove(os.path.join(self.out, name))
                result, table = self.filter(self.kept_pairs, **tasks)
                self.assertEqual(self.plots(), ["%s_covPlot.%s" % (plotted, kind) for kind in FORMATS])
                coverage = [row for row in table if row.startswith("Merlin coverage for ")]
                self.assertEqual(len(coverage), 1 + (tasks["host_removal"] or tasks["trimming"]) + tasks["deduplication"])
                for row in coverage:
                    self.assertGreater(float(table[row]), 0, row)
                self.assertEqual(result.warnings, [])
                self.assertNotIn("No coverage plot", self.text("s_logFile.txt"))

    def test_no_plot_when_the_most_filtered_reads_have_no_hcmv_reads(self):
        # The host holds the HCMV reads' region, so host removal takes them all; the original reads had some.
        result, table = self.filter(self.hcmv_pairs + self.other_pairs, host_removal=True, trimming=False)
        self.assertEqual(self.plots(), [])
        self.assertGreater(float(table["Merlin coverage for original reads"]), 0)
        log = self.text("s_logFile.txt")
        self.assertIn("No coverage plot for deduplicated reads: none of them match HCMV", log)
        self.assertEqual(log.count("No coverage plot"), 1)
        self.assertEqual(result.warnings, ["no reads after host reads removal match HCMV (Merlin)"])

    def test_no_hcmv_reads_at_all_logs_one_line(self):
        result, _ = self.filter(self.other_pairs)
        self.assertEqual(self.plots(), [])
        self.assertEqual(self.text("s_logFile.txt").count("No coverage plot"), 1)
        self.assertEqual(result.warnings, [NO_HCMV])


if __name__ == "__main__":
    unittest.main()
