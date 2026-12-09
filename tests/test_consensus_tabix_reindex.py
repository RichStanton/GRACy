"""Regression tests for #54: tabix must always rebuild each portion's index (hardening).

Why this exists
---------------
Assembly stages 4 and 6 build the consensus in portions. Each portion bgzips its filtered VCF and
indexes it, and the previous portion's `.tbi` is never deleted. Plain `tabix` refuses to overwrite
an index that is at least as new as the data (exit 1). If that ever happened, `bcftools consensus`
would read the stale index, apply NONE of the portion's variants, and still exit 0.

In practice portions are minutes apart, so the old index is always older and gets rebuilt: a full
merlinVar assembly gave a byte-identical genome with and without the fix. `tabix -f` removes the
edge case (same-second timestamps), and is needed before tabix runs under the command runner,
where a refusal would fail the sample.

* Guard (always runs): every live tabix call in the assembly pipeline (assemblypipeline.py, #14) uses -f.
* Reproduction (skips without the bundled toolchain): with an index not older than the data,
  plain tabix refuses and the variant is skipped; `tabix -f` always applies it.
"""

import os
import re
import shutil
import subprocess
import tempfile
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))
import toolrunner  # noqa: E402

ASSEMBLY = os.path.join(REPO, "src", "scripts", "utils", "assemblypipeline.py")


def _bin(tool):
    """The tool as the runner runs it (its env from the table: tabix/bgzip moved to current in #196)."""
    env, *argv = toolrunner.TOOLS[tool]
    return os.path.join(REPO, "src", env, "bin", argv[-1])


TABIX, BGZIP, BCFTOOLS = _bin("tabix"), _bin("bgzip"), _bin("bcftools")

VCF = ("##fileformat=VCFv4.2\n##contig=<ID={contig},length=20>\n"
       "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n{contig}\t3\t.\tA\tG\t.\tPASS\t.\n")


class TabixCallsReindex(unittest.TestCase):

    def test_every_live_tabix_call_forces_a_fresh_index(self):
        calls = []
        with open(ASSEMBLY) as fh:
            for n, line in enumerate(fh, 1):
                if line.lstrip().startswith("#") or "tabix" not in line:
                    continue
                calls.append((n, line.strip()))
        self.assertTrue(calls, "expected tabix calls in assemblypipeline.py")
        for n, line in calls:
            with self.subTest(line=n):
                self.assertTrue(re.search(r'tabix["\s,]+(-f\b|"-f")', line) or 'tabix -f ' in line,
                                "line %d runs tabix without -f (stale index => variants skipped):\n%s"
                                % (n, line))


@unittest.skipUnless(all(os.path.exists(p) for p in (TABIX, BGZIP, BCFTOOLS)),
                     "bundled tabix/bgzip (src/conda) and bcftools (src/condaLegacy) not installed")
class StaleIndexSkipsVariants(unittest.TestCase):

    def setUp(self):
        self.work = tempfile.mkdtemp(prefix="tabix54_")
        self.addCleanup(shutil.rmtree, self.work)

    def sh(self, *argv, stdin=None, stdout=None):
        return subprocess.run(list(argv), cwd=self.work, stdin=stdin, stdout=stdout,
                              stderr=subprocess.DEVNULL)

    def portion(self, contig, tabix_args):
        """One portion, as the pipeline does it: bgzip the VCF, index it, call consensus.

        Any index left by the previous portion is made exactly as new as the fresh data: the
        same-second case in which plain tabix refuses to rebuild it.
        """
        vcf = os.path.join(self.work, "output_filtered.vcf")
        with open(vcf, "w") as fh:
            fh.write(VCF.format(contig=contig))
        with open(vcf + ".gz", "wb") as out:
            self.sh(BGZIP, "-c", vcf, stdout=out)
        tbi = vcf + ".gz.tbi"
        if os.path.exists(tbi):
            data_mtime = os.stat(vcf + ".gz").st_mtime
            os.utime(tbi, (data_mtime, data_mtime))
        self.sh(TABIX, *(tabix_args + ["output_filtered.vcf.gz"]))
        ref = os.path.join(self.work, contig + ".fa")
        with open(ref, "w") as fh:
            fh.write(">%s\nAAAAAAAAAACCCCCCCCCC\n" % contig)
        out = self.sh(BCFTOOLS, "consensus", "-s", "-", "-f", ref, "output_filtered.vcf.gz",
                      stdout=subprocess.PIPE).stdout.decode()   # as assembly calls it (#197)
        return out.splitlines()[1]

    def test_stale_index_not_older_than_data_makes_plain_tabix_skip_the_variant(self):
        self.assertEqual(self.portion("portion1", []), "AAGAAAAAAACCCCCCCCCC")
        self.assertEqual(self.portion("portion2", []), "AAAAAAAAAACCCCCCCCCC",
                         "documents the edge case: stale index => variant silently skipped")

    def test_reindexing_each_portion_applies_its_variants(self):
        self.assertEqual(self.portion("portion1", ["-f"]), "AAGAAAAAAACCCCCCCCCC")
        self.assertEqual(self.portion("portion2", ["-f"]), "AAGAAAAAAACCCCCCCCCC")


if __name__ == "__main__":
    unittest.main()
