"""`bedtools bamtofastq` writes each read once (#199: why bedtools is held at 2.29.2).

joinScaffolds.py takes the reads left unmapped beside a mapped mate (`samtools view -F 8 -f 4`),
turns them into FASTQ with `bedtools bamtofastq`, and clusters them with cd-hit-est. From 2.30.0 on,
bamtofastq writes every record twice (bedtools2 issues #956, #1058, #1132; fixed on master after
2.31.1, the latest release). #199's step 2 measured it on the joiners' own input: 2.29.2 wrote 489
reads, 2.31.1 wrote the same 489 twice each. So bedtools stays at 2.29.2 until a release carries the
fix; this probe fails on any bedtools that repeats records.
"""

import os
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "src")
sys.path.insert(0, os.path.join(SRC, "scripts", "utils"))
import toolrunner  # noqa: E402


def _bin(tool):
    env, *argv = toolrunner.TOOLS[tool]
    return os.path.join(SRC, env, "bin", argv[-1])


BEDTOOLS, SAMTOOLS = _bin("bedtools"), _bin("samtools")

SEQ, QUAL = "ACGTACGTAC", "IIIIIIIIII"
# Unmapped reads whose mate is mapped, as joinScaffolds selects them (flags 69, 133, 101, 165).
READS = [("r1", 69), ("r2", 133), ("r3", 101), ("r4", 165)]
SAM = "@HD\tVN:1.6\tSO:unsorted\n@SQ\tSN:c\tLN:100\n" + "".join(
    "%s\t%d\tc\t10\t0\t*\t=\t10\t0\t%s\t%s\n" % (name, flag, SEQ, QUAL) for name, flag in READS)


@unittest.skipUnless(os.path.exists(BEDTOOLS) and os.path.exists(SAMTOOLS),
                     "bundled bedtools/samtools not installed")
class BamToFastqWritesEachReadOnce(unittest.TestCase):

    def test_each_unmapped_read_appears_once(self):
        with tempfile.TemporaryDirectory() as d:
            sam, bam, fq = (os.path.join(d, n) for n in ("in.sam", "in.bam", "out.fastq"))
            with open(sam, "w") as f:
                f.write(SAM)
            with open(bam, "wb") as f:
                subprocess.run([SAMTOOLS, "view", "-bS", sam], stdout=f, check=True)
            subprocess.run([BEDTOOLS, "bamtofastq", "-i", bam, "-fq", fq], check=True,
                           stderr=subprocess.DEVNULL)
            with open(fq) as f:
                names = [line.strip()[1:] for i, line in enumerate(f) if i % 4 == 0]
        self.assertEqual(sorted(names), [name for name, _ in READS])


if __name__ == "__main__":
    unittest.main()
