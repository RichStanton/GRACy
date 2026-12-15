"""ENA submission checks the tables before anything is sent (#351).

For each selected sample, `check_inputs` checks the rows it will use: one row in the reads table, and
in the sample table when creating samples; a project-table row when creating a project; enough columns
(project 4, sample 15, reads 10), extra ones empty; the required cells filled; and both FASTQ files a
reads-table row names present in the input folder. Every problem goes in one Problem, a line each,
naming the table, the row (as a spreadsheet numbers it) and the sample, so the window's dialog lists
them all at once. Uses test_dbsubmissionpipeline's fake installation (stub curl and java, no network).
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_dbsubmissionpipeline import Install, dp  # noqa: E402

TEXT = "The tables need fixing: nothing was sent."
READS = ["PRJEB9", "ERS9", None, "Illumina", "300", "GENOMIC", "RANDOM", "WGS", None, None]
SAMPLE = [None, "C", "T", "10359", "HCMV", "United Kingdom", "human", "sick", "blood", "F", "Homo sapiens",
          "me", "us", "i1", "2019-03-15"]


class Tables(Install):

    def reads_line(self, name, cells=None, fastqs=True):
        row = list(READS)
        row[2], row[8], row[9] = name, name + "_1.fastq.gz", name + "_2.fastq.gz"
        row = cells(row) if cells else row
        with open(self.reads, "a") as fh:
            fh.write("\t".join(row) + "\n")
        if fastqs:
            for fq in (name + "_1.fastq.gz", name + "_2.fastq.gz"):
                with open(os.path.join(self.inputs, fq), "w") as fh:
                    fh.write("@r\nACGT\n+\nIIII\n")

    def sample_line(self, name, cells=None):
        row = [name] + SAMPLE[1:]
        row = cells(row) if cells else row
        with open(self.samples, "a") as fh:
            fh.write("\t".join(row) + "\n")

    def refused(self, names=("s1",), **overrides):
        """The problem's lines; asserts there is exactly the one tables problem."""
        problems = dp.check_inputs([self.pair(n) for n in names], self.settings(**overrides))
        self.assertEqual([p.text for p in problems], [TEXT])
        return problems[0].detail.splitlines()

    def accepted(self, names=("s1",), **overrides):
        self.assertEqual(dp.check_inputs([self.pair(n) for n in names], self.settings(**overrides)), [])


class EachSampleHasItsRow(Tables):

    def test_good_tables_are_accepted(self):
        self.reads_line("s1")
        self.sample_line("s1")
        self.accepted(new_project=True, new_samples=True)

    def test_a_sample_with_no_reads_row_is_refused_and_nothing_is_sent(self):
        # Before #351 it failed mid-batch, after its sample had been registered at ENA.
        self.reads_line("s2")
        self.sample_line("s1")
        self.sample_line("s2")
        self.assertEqual(self.refused(("s1", "s2"), new_samples=True), ["Reads table: no row for sample s1."])
        with self.assertRaises(ValueError):
            self.run_batch([self.pair("s1"), self.pair("s2")], new_samples=True)
        self.assertEqual(os.listdir(self.batch_dir), [])

    def test_a_sample_with_no_sample_row_when_creating_samples(self):
        self.reads_line("s1")
        self.assertEqual(self.refused(new_samples=True), ["Sample table: no row for sample s1."])
        self.accepted(new_samples=False)

    def test_a_project_table_with_no_row_when_creating_a_project(self):
        self.reads_line("s1")
        self.project = self.table("project.tsv", "alias\tname\ttitle\tdescription\n")
        self.assertEqual(self.refused(new_project=True), ["Project table: no row for the project."])
        self.accepted(new_project=False)

    def test_two_rows_for_one_sample_are_refused_naming_both(self):
        # The reads were submitted twice, once per row.
        self.reads_line("s1")
        self.reads_line("s2")
        self.reads_line("s1")
        self.sample_line("s1")
        self.sample_line("s1")
        self.assertEqual(self.refused(new_samples=True), [
            "Sample table, rows 2 and 3: both are for sample s1. Keep one.",
            "Reads table, rows 2 and 4: both are for sample s1. Keep one."])

    def test_rows_for_samples_not_selected_are_not_checked(self):
        self.reads_line("s1")
        self.reads_line("other", cells=lambda r: r[:5], fastqs=False)
        self.reads_line("other", fastqs=False)
        self.accepted()


class EachRowIsComplete(Tables):

    def test_a_short_row(self):
        self.reads_line("s1", cells=lambda r: r[:9])
        self.sample_line("s1", cells=lambda r: r[:10])
        self.project = self.table("project.tsv", "alias\tname\ttitle\tdescription\nproj\tP\tT\n")
        self.assertEqual(self.refused(new_project=True, new_samples=True), [
            "Project table, row 2: 3 columns; the table has 4.",
            "Sample table, row 2 (s1): 10 columns; the table has 15.",
            "Reads table, row 2 (s1): 9 columns; the table has 10."])

    def test_a_filled_extra_column(self):
        self.reads_line("s1", cells=lambda r: r + ["", "note"])
        self.assertEqual(self.refused(), ["Reads table, row 2 (s1): column 12 isn't empty; the table has 10 columns."])

    def test_empty_extra_columns_are_accepted(self):
        self.reads_line("s1", cells=lambda r: r + ["", ""])
        self.sample_line("s1", cells=lambda r: r + [""])
        self.accepted(new_samples=True)

    def test_an_empty_required_cell(self):
        self.reads_line("s1", cells=lambda r: r[:3] + [""] + r[4:])
        self.sample_line("s1", cells=lambda r: r[:3] + [" "] + r[4:])
        self.project = self.table("project.tsv", "alias\tname\ttitle\tdescription\nproj\t\tT\tD\n")
        self.assertEqual(self.refused(new_project=True, new_samples=True), [
            "Project table, row 2: no name (column 2).",
            "Sample table, row 2 (s1): no taxonID (column 4).",
            "Reads table, row 2 (s1): no instrument (column 4)."])

    def test_every_required_reads_cell(self):
        names = {0: "projectAccession", 1: "sampleAccession", 3: "instrument", 4: "insertSize",
                 5: "librarySource", 6: "librarySelection", 7: "libraryStrategy", 8: "fq1", 9: "fq2"}
        for column, name in names.items():
            with self.subTest(name=name):
                self.reads = self.table("reads.tsv", "headings\n")
                self.reads_line("s1", cells=lambda r: r[:column] + [""] + r[column + 1:])
                self.assertEqual(self.refused(), ["Reads table, row 2 (s1): no %s (column %d)." % (name, column + 1)])

    def test_the_accessions_are_not_needed_for_what_gracy_creates(self):
        self.reads_line("s1", cells=lambda r: ["", ""] + r[2:])
        self.sample_line("s1")
        self.accepted(new_project=True, new_samples=True)
        self.assertEqual(self.refused(new_project=True), ["Reads table, row 2 (s1): no sampleAccession (column 2)."])

    def test_an_empty_optional_last_cell_is_accepted(self):
        # Each line was read with .rstrip(), which dropped the tabs of an empty last cell.
        self.reads_line("s1")
        self.sample_line("s1", cells=lambda r: r[:13] + [""] + r[14:])   # isolate, the last optional cell
        self.sample_line("s2", cells=lambda r: r[:6] + [""] * 8 + r[14:])  # every optional cell empty
        self.reads_line("s2")
        self.accepted(("s1", "s2"), new_samples=True)


class TheFastqsAreThere(Tables):

    def test_a_missing_fastq(self):
        self.reads_line("s1", fastqs=False)
        open(os.path.join(self.inputs, "s1_1.fastq.gz"), "w").close()
        self.assertEqual(self.refused(), [
            'Reads table, row 2 (s1): fq2 "s1_2.fastq.gz" isn\'t in the input folder %s.' % self.inputs])


class EveryProblemAtOnce(Tables):

    def test_every_problem_is_listed_and_nothing_is_sent(self):
        self.reads_line("s1", cells=lambda r: r[:3] + [""] + r[4:])
        self.reads_line("s3", fastqs=False)
        self.sample_line("s1", cells=lambda r: r[:14] + ["15/03/2019"])
        self.assertEqual(self.refused(("s1", "s2", "s3"), new_samples=True), [
            "Sample table, row 2 (s1): collection date \"15/03/2019\" isn't a form ENA accepts. Write it as "
            "2019-03-15, 2019-03 or 2019, with the column formatted as text in your spreadsheet.",
            "Sample table: no row for sample s2.",
            "Sample table: no row for sample s3.",
            "Reads table, row 2 (s1): no instrument (column 4).",
            "Reads table: no row for sample s2.",
            'Reads table, row 3 (s3): fq1 "s3_1.fastq.gz" isn\'t in the input folder %s.' % self.inputs,
            'Reads table, row 3 (s3): fq2 "s3_2.fastq.gz" isn\'t in the input folder %s.' % self.inputs])
        with self.assertRaises(ValueError):
            self.run_batch([self.pair(n) for n in ("s1", "s2", "s3")], new_samples=True)
        self.assertEqual(os.listdir(self.batch_dir), [])


if __name__ == "__main__":
    unittest.main()
