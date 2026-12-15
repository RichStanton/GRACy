"""ENA submission sends each new sample's collection date, and checks it and the country first (#349).

ENA's default checklist (ERC000011) makes `collection date` and `geographic location (country and/or
sea)` mandatory. The date is the sample table's 15th column. With Create new sample(s) = Yes, every
selected sample's row is checked against the checklist before anything is sent; every bad row is listed
in one problem. Uses test_dbsubmissionpipeline's fake installation (stub curl and java, no network).
"""

import os
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_dbsubmissionpipeline import Install, dp  # noqa: E402

ROW = ["C", "T", "10359", "HCMV", "United Kingdom", "human", "sick", "blood", "F", "Homo sapiens", "me", "us", "i1"]


class SampleTable(Install):

    def setUp(self):
        super().setUp()
        for name in ("s1", "s2", "s3"):   # their reads rows: the reads table is checked too (#351)
            self.reads_row(name)

    def sample_row(self, alias, date="2019-03-15", country="United Kingdom", columns=None):
        row = [alias] + ROW[:4] + [country] + ROW[5:] + ([] if date is None else [date])
        with open(self.samples, "a") as fh:
            fh.write("\t".join(row[:columns]) + "\n")


class TheDateIsSent(SampleTable):

    def test_a_new_sample_carries_its_collection_date(self):
        self.sample_row("s1", date="2019-03")
        results = self.run_batch([self.pair("s1")], new_samples=True)
        self.assertEqual([r.ok for r in results], [True], self.lines)
        sample = ET.parse(self.out("s1_sample.xml")).getroot().find("SAMPLE")
        attributes = {a.find("TAG").text: a.find("VALUE").text for a in sample.iter("SAMPLE_ATTRIBUTE")}
        self.assertEqual(attributes["collection date"], "2019-03")


class CheckedFirst(SampleTable):

    def problems(self, pairs=None, **overrides):
        settings = dict(new_samples=True)
        settings.update(overrides)
        return dp.check_inputs(pairs or [self.pair("s1")], self.settings(**settings))

    def refused(self, pairs=None, **overrides):
        problems = self.problems(pairs, **overrides)
        self.assertEqual([p.text for p in problems], [dp.TABLES_REFUSED])
        return problems[0].detail.splitlines()

    def test_a_table_without_the_date_column_is_refused(self):
        self.sample_row("s1", date=None)
        detail = self.refused()
        self.assertEqual(detail[0], 'Sample table, row 2 (s1): no collection date. Put it in column 15, or "not collected" '
                                    "if it isn't known.")
        with self.assertRaises(ValueError):   # and submit_batch sends nothing
            self.run_batch([self.pair("s1")], new_samples=True)
        self.assertEqual(os.listdir(self.batch_dir), [])

    def test_a_date_ena_would_refuse(self):
        # A spreadsheet date cell saved as text in the computer's own style; a month without its 0; a word.
        for date in ("15/03/2019", "3/15/2019", "2019-3-5", "unknown", "March 2019"):
            with self.subTest(date=date):
                self.samples = self.table("samples.tsv", "headings\n")
                self.sample_row("s1", date=date)
                self.assertEqual(self.refused(), [
                    'Sample table, row 2 (s1): collection date "%s" isn\'t a form ENA accepts. Write it as 2019-03-15, '
                    "2019-03 or 2019, with the column formatted as text in your spreadsheet." % date])

    def test_every_form_ena_accepts(self):
        for date in ("2019", "2019-03", "2019-03-15", "2008-01-23T19:23:10", "2008-01-23T19:23:10+00",
                     "2018/2019", "not collected", "not provided", "restricted access",
                     "missing: control sample", "missing: human-identifiable"):
            with self.subTest(date=date):
                self.samples = self.table("samples.tsv", "headings\n")
                self.sample_row("s1", date=date)
                self.assertEqual(self.problems(), [])

    def test_a_country_not_on_enas_list(self):
        for country, hint in (("UK", ""), ("England", ""), ("united kingdom", ' ENA spells it "United Kingdom".')):
            with self.subTest(country=country):
                self.samples = self.table("samples.tsv", "headings\n")
                self.sample_row("s1", country=country)
                self.assertEqual(self.refused(), [
                    'Sample table, row 2 (s1): country "%s" isn\'t on ENA\'s list of countries and seas (column 6).%s'
                    % (country, hint)])

    def test_countries_and_terms_on_the_list(self):
        for country in ("United Kingdom", "USA", "Germany", "not collected", "missing: control sample"):
            with self.subTest(country=country):
                self.samples = self.table("samples.tsv", "headings\n")
                self.sample_row("s1", country=country)
                self.assertEqual(self.problems(), [])

    def test_every_bad_row_is_listed_at_once(self):
        self.sample_row("s1", date="15/03/2019", country="UK")
        self.sample_row("s2")
        self.sample_row("s3", date=None)
        detail = self.refused(pairs=[self.pair("s1"), self.pair("s2"), self.pair("s3")])
        self.assertEqual([line.split(":")[0] for line in detail], ["Sample table, row 2 (s1)"] * 2 + ["Sample table, row 4 (s3)"])

    def test_rows_for_other_samples_are_not_checked(self):
        self.sample_row("other", date="15/03/2019", country="UK")
        self.sample_row("s1")
        self.assertEqual(self.problems(), [])

    def test_no_date_is_needed_without_new_samples(self):
        self.sample_row("s1", date=None, country="UK")
        self.assertEqual(self.problems(new_samples=False), [])


if __name__ == "__main__":
    unittest.main()
