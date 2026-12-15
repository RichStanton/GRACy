"""ENA submission's tables reach ENA as the user typed them (#348).

Table values go into project.xml and <sample>_sample.xml escaped, so `&`, `<`, `>`, `"` and `'` can't
break them; the three tables are read as a spreadsheet saves tab-delimited text (its quoting undone, a
line break or tab inside a cell made one space), in UTF-8 or else Windows-1252, as Excel writes it.
Uses test_dbsubmissionpipeline's fake installation (stub curl and java, no network).
"""

import os
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_dbsubmissionpipeline import Install, dp  # noqa: E402

AWKWARD = "Smith & Jones <lab> \"A\" 'B'"


class ProjectXml(Install):

    def project_table(self, *values):
        self.project = self.table("project.tsv", "alias\tname\ttitle\tdescription\n" + "\t".join(values) + "\n")

    def project_xml(self):
        return ET.parse(self.out("project.xml")).getroot().find("PROJECT")

    def test_awkward_characters_reach_the_project_as_typed(self):
        self.project_table("p&<\"'>", AWKWARD + " name", AWKWARD + " title", AWKWARD + " description")
        self.reads_row("s1")
        self.run_batch([self.pair("s1")], new_project=True)
        project = self.project_xml()
        self.assertEqual(project.get("alias"), "p&<\"'>")
        self.assertEqual([project.find(tag).text for tag in ("NAME", "TITLE", "DESCRIPTION")],
                         [AWKWARD + " name", AWKWARD + " title", AWKWARD + " description"])


SAMPLE_TAGS = ("geographic location (country and/or sea)", "host common name", "host health state",
               "isolation source host associated", "host sex", "host scientific name", "collector name",
               "collecting institution", "isolate", "collection date")


class SampleXml(Install):

    def sample_xml(self, alias):
        return ET.parse(self.out(alias + "_sample.xml")).getroot().find("SAMPLE")

    def test_awkward_characters_reach_the_sample_as_typed(self):
        # The alias is the sample's name, so it stays plain; so do the country and the collection date,
        # which must be on ENA's list (#349). Every other column carries them.
        values = ["%s %d" % (AWKWARD, n) for n in range(1, 14)] + ["2019-03-15"]
        values[4] = "United Kingdom"
        with open(self.samples, "a") as fh:
            fh.write("\t".join(["s1"] + values) + "\n")
        self.reads_row("s1")
        self.run_batch([self.pair("s1")], new_samples=True)
        sample = self.sample_xml("s1")
        self.assertEqual(sample.get("center_name"), values[0])
        self.assertEqual([sample.find("TITLE").text, sample.find("SAMPLE_NAME/TAXON_ID").text,
                          sample.find("SAMPLE_NAME/SCIENTIFIC_NAME").text], values[1:4])
        attributes = {a.find("TAG").text: a.find("VALUE").text for a in sample.iter("SAMPLE_ATTRIBUTE")}
        self.assertEqual([attributes[tag] for tag in SAMPLE_TAGS], values[4:])


SAMPLE_ROW = ["s1", "C", "T", "10359", "HCMV", "United Kingdom", "human", "sick", "blood", "F", "Homo sapiens", "me", "us",
              "i1", "2019-03-15"]
READS_ROW = ["PRJEB9", "ERS9", "s1", "Illumina", "300", "GENOMIC", "RANDOM", "WGS", "s1_1.fastq.gz", "s1_2.fastq.gz"]


class AsASpreadsheetSavesThem(Install):
    """What Excel and LibreOffice write as tab-delimited text, for cells as the user typed them."""

    def setUp(self):
        super().setUp()
        self.fastqs("s1")   # READS_ROW's, in the input folder

    def write(self, path, header, row, encoding="utf-8"):
        with open(path, "w", encoding=encoding, newline="") as fh:
            fh.write(header + "\t".join(row) + "\n")

    def run_all(self, project, sample, reads, encoding="utf-8"):
        self.write(self.project, "alias\tname\ttitle\tdescription\n", project, encoding)
        self.write(self.samples, "alias\tcenter\ttitle\ttaxon\tname\tgeo\thost\thealth\tsource\tsex\thostname"
                   "\tcollector\tinstitution\tisolate\tdate\n", sample, encoding)
        self.write(self.reads, "project\tsample\talias\tinstrument\tinsert\tsource\tselection\tstrategy"
                   "\tfq1\tfq2\n", reads, encoding)
        results = self.run_batch([self.pair("s1")], new_project=True, new_samples=True)
        self.assertEqual([r.ok for r in results], [True], self.lines)

    def project_value(self, tag):
        return ET.parse(self.out("project.xml")).getroot().find("PROJECT/" + tag).text

    def sample_attribute(self, tag):
        sample = ET.parse(self.out("s1_sample.xml")).getroot()
        return {a.find("TAG").text: a.find("VALUE").text for a in sample.iter("SAMPLE_ATTRIBUTE")}[tag]

    def manifest(self):
        with open(self.out("s1_manifestFile.txt")) as fh:
            return dict(line.rstrip("\n").split("\t", 1) for line in fh)

    def test_a_quoted_cell_reads_as_typed(self):
        # Typed: Isolates from the "CMV" study. Saved: the cell in quotes, its own quotes doubled.
        self.run_all(["proj", "P", "T", '"Isolates from the ""CMV"" study"'],
                     SAMPLE_ROW[:11] + ['"Ana ""the collector"" Lopes"'] + SAMPLE_ROW[12:],
                     READS_ROW[:3] + ['"Illumina ""NextSeq"" 500"'] + READS_ROW[4:])
        self.assertEqual(self.project_value("DESCRIPTION"), 'Isolates from the "CMV" study')
        self.assertEqual(self.sample_attribute("collector name"), 'Ana "the collector" Lopes')
        self.assertEqual(self.manifest()["INSTRUMENT"], 'Illumina "NextSeq" 500')

    def test_a_line_break_or_tab_in_a_cell_is_one_space(self):
        # Alt+Enter in a cell: saved quoted, with the line break inside. A pasted tab: the same.
        self.run_all(["proj", "P", "T", '"First line\r\nsecond line"'],
                     SAMPLE_ROW[:12] + ['"Hospital\n\nof the North"'] + SAMPLE_ROW[13:],
                     READS_ROW[:3] + ['"Illumina\tMiSeq"'] + READS_ROW[4:])
        self.assertEqual(self.project_value("DESCRIPTION"), "First line second line")
        self.assertEqual(self.sample_attribute("collecting institution"), "Hospital of the North")
        self.assertEqual(self.manifest()["INSTRUMENT"], "Illumina MiSeq")
        self.assertEqual(self.manifest()["INSERT_SIZE"], "300")   # the manifest's lines are intact

    def test_a_utf8_table_with_a_byte_order_mark(self):
        self.write(self.project, "﻿alias\tname\ttitle\tdescription\n", ["proj", "P", "T", "Hôpital Necker"])
        self.run_all_but_project(SAMPLE_ROW[:11] + ["Müller"] + SAMPLE_ROW[12:])
        self.assertEqual(self.project_value("DESCRIPTION"), "Hôpital Necker")
        self.assertEqual(self.sample_attribute("collector name"), "Müller")
        with open(self.out("project.xml"), "rb") as fh:
            self.assertIn("Hôpital".encode("utf-8"), fh.read())

    def test_a_windows_1252_table_as_excel_saves_it(self):
        self.run_all(["proj", "P", "T", "Hôpital Necker"], SAMPLE_ROW[:11] + ["Müller"] + SAMPLE_ROW[12:],
                     READS_ROW, encoding="cp1252")
        self.assertEqual(self.project_value("DESCRIPTION"), "Hôpital Necker")
        self.assertEqual(self.sample_attribute("collector name"), "Müller")
        with open(self.out("s1_sample.xml"), "rb") as fh:
            self.assertIn("Müller".encode("utf-8"), fh.read())

    def run_all_but_project(self, sample):
        self.write(self.samples, "alias\tcenter\ttitle\ttaxon\tname\tgeo\thost\thealth\tsource\tsex\thostname"
                   "\tcollector\tinstitution\tisolate\tdate\n", sample, "utf-8")
        self.write(self.reads, "project\tsample\talias\tinstrument\tinsert\tsource\tselection\tstrategy"
                   "\tfq1\tfq2\n", READS_ROW, "utf-8")
        results = self.run_batch([self.pair("s1")], new_project=True, new_samples=True)
        self.assertEqual([r.ok for r in results], [True], self.lines)

    def test_reading_stops_at_the_first_blank_row_as_before(self):
        # s2's row, after the blank one, isn't read: so s2 has none, and is refused before anything is sent (#351).
        self.fastqs("s2")
        with open(self.reads, "a") as fh:
            fh.write("\t".join(READS_ROW) + "\n\t\t\n" + "\t".join(READS_ROW[:2] + ["s2"] + READS_ROW[3:]) + "\n")
        problems = dp.check_inputs([self.pair("s1"), self.pair("s2")], self.settings())
        self.assertEqual([p.detail for p in problems], ["Reads table: no row for sample s2."])


if __name__ == "__main__":
    unittest.main()
