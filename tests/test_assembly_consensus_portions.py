"""Stages 4 and 6 call consensus on three genome portions through ONE function (#60).

Each stage ran the same 14-step block (extract the portion, bowtie2, samtools view, picard
AddOrReplaceReadGroups / MarkDuplicates / CreateSequenceDictionary, samtools faidx / mpileup, varscan,
varscanFilter.py, vcf-sort, bgzip, tabix, bcftools consensus) three times: ~420 near-identical lines
that differed only in coordinates, output names and a "./". Now `consensusPortion()` runs one portion,
and `consensus_portions()` gives each portion's coordinates and its (inconsistent, but kept exactly)
VCF names. The assembly goldens and a file-by-file comparison of 4_/6_createConsensus prove the outputs
are unchanged.

Also #60: the dead helpers completeGenome.py and joinScaffolds_trivial.py are deleted.

- SourceGuard: no deps.
- ConsensusPortions: needs the bundled interpreter (assemblyQt imports PyQt5/Bio); skipped otherwise.
"""

import importlib.util
import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSEMBLY = os.path.join(REPO, "src", "scripts", "assembly", "assemblyQt.py")
UTILS = os.path.join(REPO, "src", "scripts", "assembly", "utils")


def _load():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("assemblyQt_portions", ASSEMBLY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


try:
    assemblyQt = _load()
    _IMPORT_ERR = None
except Exception as exc:  # heavy deps absent outside the bundled env (CI)
    assemblyQt, _IMPORT_ERR = None, exc


def method_source(src, name):
    start = src.index("\tdef %s(" % name)
    end = src.index("\n\tdef ", start + 1)
    return src[start:end]


class SourceGuard(unittest.TestCase):

    def setUp(self):
        self.src = open(ASSEMBLY).read()

    def test_the_portion_steps_appear_once(self):
        # Once in consensusPortion; stage 6's whole-genome pass after the portions is the other one.
        for step in ('"varscan", "mpileup2cns"', '"picard", "AddOrReplaceReadGroups"',
                     '"picard", "MarkDuplicates"', '"bcftools", "consensus"'):
            self.assertEqual(self.src.count(step), 2, step)
        self.assertEqual(self.src.count('"extractSeqByRange.py", "finalScaffold.fasta", "finalScaffold"'), 1)

    def test_both_stages_run_every_portion_through_the_function(self):
        calls = re.findall(r"for (\w+) in consensus_portions\(assemblyLength\):\n\t+self\.consensusPortion\(runner, installationDirectory, \*\1\)", self.src)
        self.assertEqual(len(calls), 2, "stage 4 and stage 6")

    def test_function_does_not_bypass_the_runner(self):
        body = method_source(self.src, "consensusPortion")
        code = "\n".join(l.split("#", 1)[0] for l in body.split("\n"))
        self.assertNotRegex(code, r"\bos\.system\(")
        self.assertNotRegex(code, r"(?<![\w.])exit\(\)")

    def test_dead_helpers_are_gone(self):
        for name in ("completeGenome.py", "joinScaffolds_trivial.py"):
            self.assertFalse(os.path.exists(os.path.join(UTILS, name)), name)
        self.assertNotIn("joinScaffolds_trivial", self.src)
        self.assertTrue(os.path.exists(os.path.join(UTILS, "completeGenome2.py")), "the live one stays")


@unittest.skipUnless(assemblyQt is not None, "assemblyQt not importable: %s" % _IMPORT_ERR)
class ConsensusPortions(unittest.TestCase):

    def test_coordinates_and_output_names_are_the_old_ones(self):
        self.assertEqual(assemblyQt.consensus_portions(235645), [
            ("1", "15001", "first", "output_firstPortion.vcf", "output_firstPortion_filtered.vcf"),
            ("15001", "225645", "second", "output_secondPortion.vcf", "output_filtered_secondPortion.vcf"),
            ("225645", "2000000", "third", "output_thirdPortion.vcf", "output_filtered_thirdPortion.vcf"),
        ])


if __name__ == "__main__":
    unittest.main()
