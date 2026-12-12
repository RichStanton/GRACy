"""Annotation checks each genome it is given before parsing it (#225).

Only the genome given to annotate is checked: the first non-blank line starts with `>`, there is exactly
one record, and it has sequence. Otherwise the genome fails in stage "gene models" with a message that
says why, and the batch carries on. A leading comment is rejected, not skipped: Biopython 1.86 skipped
it, 1.87 on raises, and either way a FASTA that isn't one genome sequence would be mis-annotated or
fail at makeblastdb with BLAST's message. A multi-record file was the silent case: the last record was
annotated with hits from all of them.
"""

import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

try:
    import annotationpipeline as ap
    _IMPORT_ERR = None
except Exception as exc:   # Biopython absent outside the app env (src/condaApp)
    ap, _IMPORT_ERR = None, exc


@unittest.skipUnless(ap is not None, "annotationpipeline not importable: %s" % _IMPORT_ERR)
class CheckGenome(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="genome225_")
        self.addCleanup(shutil.rmtree, self.dir)

    def genome(self, text, name="x.fasta"):
        path = os.path.join(self.dir, name)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def refused(self, text):
        with self.assertRaises(ap.GenomeFileError) as caught:
            ap.check_genome(self.genome(text), "x.fasta")
        return str(caught.exception)

    def test_one_record_with_sequence_passes(self):
        ap.check_genome(self.genome(">merlin\nACGT\nACGT\n"), "x.fasta")

    def test_blank_lines_before_the_header_are_allowed(self):
        ap.check_genome(self.genome("\n\n>merlin\nACGT\n"), "x.fasta")

    def test_a_leading_comment_is_refused(self):
        self.assertEqual(self.refused("# assembled 2026\n>merlin\nACGT\n"),
                         "x.fasta is not a FASTA file: its first line doesn't start with '>'")

    def test_not_fasta_is_refused(self):
        # The failing-sample smoke test's broken.fasta.
        self.assertEqual(self.refused("not a fasta file\nACGT\n"),
                         "x.fasta is not a FASTA file: its first line doesn't start with '>'")

    def test_an_empty_file_is_refused(self):
        self.assertEqual(self.refused(""), "x.fasta is empty")
        self.assertEqual(self.refused("\n  \n"), "x.fasta is empty")

    def test_a_header_without_sequence_is_refused(self):
        self.assertEqual(self.refused(">merlin\n\n"), "x.fasta has a header but no sequence")

    def test_more_than_one_record_is_refused(self):
        self.assertEqual(self.refused(">a\nACGT\n>b\nACGT\n>c\nAC\n"),
                         "annotation takes one genome sequence per file; x.fasta has 3 records")

    def test_it_is_a_value_error(self):
        # So the batch reports it as "GenomeFileError: <message>", like the reads modules' FastqError.
        self.assertTrue(issubclass(ap.GenomeFileError, ValueError))

    def test_gene_models_checks_before_anything_runs(self):
        source = open(os.path.join(REPO, "src", "scripts", "utils", "annotationpipeline.py")).read()
        body = source[source.index("def _gene_models("):]
        self.assertLess(body.index("check_genome(genomeName, "), body.index("SeqIO.parse(genomeName"))
        self.assertLess(body.index('ctx.stage = "gene models"'), body.index("check_genome(genomeName, "))


if __name__ == "__main__":
    unittest.main()
