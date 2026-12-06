"""Removing a completed sample's intermediate files ("Leave intermediate files: No"), #129.

The fake sample folders are built from the real file list a plain assembly smoke run left in
merlin/ (tests/fixtures/intermediates/plain_smoke_merlin_files.txt: 175 files, 686 MB, before #129).
"""

import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

import intermediates  # noqa: E402

FILE_LIST = os.path.join(REPO, "tests", "fixtures", "intermediates", "plain_smoke_merlin_files.txt")

KEPT_FOR_MERLIN = sorted("""
1_cleanReads/merlin_hq_1.fastq
1_cleanReads/merlin_hq_2.fastq
1_cleanReads/qualityFiltered_1.fq
1_cleanReads/qualityFiltered_2.fq
2_spadesAssembly/assemblyStatistics.txt
2_spadesAssembly/scaffolds.fasta
3_scaffoldsOrientation/finalScaffold.fasta
3_scaffoldsOrientation/insert_size_histogram.pdf
4_createConsensus/merlin_genome.fasta
5_refineAssembly/finalScaffold.fasta
5_refineAssembly/notRefined.txt
6_createConsensus/dedupped.bai
6_createConsensus/dedupped.bam
6_createConsensus/merlin_genome.fasta
6_createConsensus/output_filtered.vcf.gz
6_createConsensus/output_filtered.vcf.gz.tbi
logFile.log
merlin.conf
tools.log
""".split())


def files_under(root):
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        for name in filenames + [d for d in dirnames if os.path.islink(os.path.join(dirpath, d))]:
            found.append(os.path.relpath(os.path.join(dirpath, name), root))
    return sorted(found)


class SampleFolder(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.sample = os.path.join(self.dir, "merlin")

    def build(self, names, project="merlin"):
        for name in names:
            path = os.path.join(self.sample, name.replace("merlin", project))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as fh:
                fh.write("x")


class TheKeepListSurvives(SampleFolder):

    def test_a_plain_smoke_run_keeps_exactly_the_keep_list(self):
        with open(FILE_LIST) as fh:
            self.build(fh.read().split())
        intermediates.remove_intermediates(self.sample, "merlin")
        self.assertEqual(files_under(self.sample), KEPT_FOR_MERLIN)

    def test_a_missing_stage_folder_is_fine(self):
        self.build(["logFile.log", "6_createConsensus/merlin_genome.fasta", "6_createConsensus/pileup.txt"])
        intermediates.remove_intermediates(self.sample, "merlin")
        self.assertEqual(files_under(self.sample), ["6_createConsensus/merlin_genome.fasta", "logFile.log"])


    def test_subfolders_go_too(self):
        self.build(["3_scaffoldsOrientation/finalScaffold.fasta", "3_scaffoldsOrientation/ragout-out/scaffolds.fasta",
                    "3_scaffoldsOrientation/__pycache__/x.pyc", "6_createConsensus/standard_output/a/b.fa"])
        intermediates.remove_intermediates(self.sample, "merlin")
        self.assertEqual(files_under(self.sample), ["3_scaffoldsOrientation/finalScaffold.fasta"])
        self.assertEqual(os.listdir(os.path.join(self.sample, "6_createConsensus")), [])

    def test_a_link_goes_but_what_it_points_to_stays(self):
        # Stage 1 links the user's own reads in when filtering is off: never delete those.
        reads = os.path.join(self.dir, "user_reads")
        os.makedirs(os.path.join(reads, "sub"))
        with open(os.path.join(reads, "r_1.fastq"), "w") as fh:
            fh.write("@r\n")
        self.build(["4_createConsensus/merlin_genome.fasta"])
        os.symlink(os.path.join(reads, "r_1.fastq"), os.path.join(self.sample, "4_createConsensus", "link.fq"))
        os.symlink(reads, os.path.join(self.sample, "4_createConsensus", "linkdir"))
        intermediates.remove_intermediates(self.sample, "merlin")
        self.assertEqual(files_under(self.sample), ["4_createConsensus/merlin_genome.fasta"])
        self.assertEqual(sorted(os.listdir(reads)), ["r_1.fastq", "sub"])

    def test_the_sample_name_is_filled_in(self):
        self.sample = os.path.join(self.dir, "HCMV_17")
        self.build(["4_createConsensus/HCMV_17_genome.fasta", "4_createConsensus/merlin_genome.fasta"])
        intermediates.remove_intermediates(self.sample, "HCMV_17")
        self.assertEqual(files_under(self.sample), ["4_createConsensus/HCMV_17_genome.fasta"])


class NothingElseIsTouched(SampleFolder):

    def test_the_sample_folder_itself_and_the_batch_folder(self):
        self.build(["logFile.log", "tools.log", "merlin.conf", "FAILED_notes.txt", "extra_dir/a.txt",
                    "6_createConsensus/pileup.txt"])
        delivered = os.path.join(self.dir, "merlin_genome.fasta")   # in the batch folder
        with open(delivered, "w") as fh:
            fh.write(">g\nACGT\n")
        intermediates.remove_intermediates(self.sample, "merlin")
        self.assertEqual(files_under(self.sample), ["FAILED_notes.txt", "extra_dir/a.txt", "logFile.log",
                                                    "merlin.conf", "tools.log"])
        self.assertTrue(os.path.isfile(delivered))


class WhatWasRemoved(SampleFolder):

    def sized(self, name, size):
        path = os.path.join(self.sample, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(b"x" * size)

    def test_files_and_bytes_removed_counting_inside_subfolders(self):
        self.sized("5_refineAssembly/test.sam", 3000)
        self.sized("6_createConsensus/standard_output/a.fa", 500)
        self.sized("6_createConsensus/standard_output/b/c.fa", 20)
        self.sized("6_createConsensus/merlin_genome.fasta", 7000)   # kept: not counted
        self.sized("logFile.log", 9000)                              # not a stage folder: not counted
        self.assertEqual(intermediates.remove_intermediates(self.sample, "merlin"), (3, 3520))

    def test_nothing_to_remove(self):
        self.sized("6_createConsensus/merlin_genome.fasta", 10)
        self.assertEqual(intermediates.remove_intermediates(self.sample, "merlin"), (0, 0))

    def test_the_log_line(self):
        self.assertEqual(intermediates.log_line(156, 546 * 1024 * 1024),
                         "Intermediate files removed: 156 files, 546 MB (Leave intermediate files: No)\n")
        self.assertEqual(intermediates.log_line(1, 400 * 1024),
                         "Intermediate files removed: 1 file, 0.4 MB (Leave intermediate files: No)\n")


class OneCleanUp(unittest.TestCase):
    """Source-level: the setting is read in one place, and stage 3's own pattern clean-up is gone."""

    def test_the_setting_is_read_once_and_stage_3_no_longer_cleans_up(self):
        with open(os.path.join(REPO, "src", "scripts", "utils", "assemblypipeline.py")) as fh:
            src = fh.read()
        self.assertEqual(src.count("settings.keep_intermediate"), 1)
        self.assertNotIn("remove_all(", src)
        self.assertNotIn('"cent*", "filled*"', src)


if __name__ == "__main__":
    unittest.main()
