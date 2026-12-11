"""Annotation's protein identity score: Bio.Align.PairwiseAligner, as pairwise2's localxx gave it (#225).

`Bio.pairwise2` is deprecated. Annotation's three uses (a truncated CDS checked against a locus's models)
were identical: `pairwise2.align.localxx(newProt, model, score_only=True)`, a local alignment scoring 1
per match, 0 per mismatch and no gap penalty, score only, so no tie-breaking. `_local_identity_score` is
the PairwiseAligner equivalent. The scores below were recorded with pairwise2 on Biopython 1.86; where
pairwise2 can still be imported, each case is also checked against it directly.

An empty sequence scores 0.0: pairwise2 returned [] (which the callers' `score / len(model)` would have
crashed on) and PairwiseAligner raises. Annotation never passes one: the truncated protein always holds
its stop codon's `*`, and no model is empty.
"""

import hashlib
import os
import random
import sys
import unittest
import warnings

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src", "scripts", "utils"))

try:
    import annotationpipeline
    from Bio import SeqIO
    _IMPORT_ERR = None
except Exception as exc:   # Biopython absent outside the bundled env
    annotationpipeline, _IMPORT_ERR = None, exc

try:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from Bio import pairwise2
except Exception:
    pairwise2 = None

# (a, b) -> pairwise2.align.localxx(a, b, score_only=True), Biopython 1.86
CASES = {
    ("MKTAYIAKQR", "MKTAYIAKQR"): 10.0,      # identical
    ("MKTAYIAKQR", "MKTAYLAKQR"): 9.0,       # one mismatch
    ("MKTAYIAKQR", "MKTAYWWIAKQR"): 10.0,    # an insertion, free
    ("MKTAY*IAKQR", "MKTAYIAKQR"): 10.0,     # a `*` from a translated stop
    ("AAAA", "TTTT"): 0.0,                   # nothing in common
    ("ACACAC", "CACACA"): 5.0,
}
# sha256 of the comma-joined "%g" scores: 300 random protein pairs (seed 225, lengths 1-80), and every
# ordered pair of proteinDB/UL4_models.fasta's 52 models.
RANDOM_DIGEST = "efa426aac9ad61d71b893f9157c2ddb5c467fa4c48c9bf93ee3b162344361f32"
UL4_DIGEST = "fe1805b546189d85b3dbc5b4beb82d68a0d12daf8bbca797c7af21d34b28fb6d"
UL4 = os.path.join(REPO, "src", "scripts", "annotation", "proteinDB", "UL4_models.fasta")


def scores_any_letter():
    """Whether this Biopython's PairwiseAligner scores a `*` (a translated stop). 1.76, which CI still
    installs (#238), allows only A-Z; GRACy's app env (1.88) allows any letter."""
    try:
        annotationpipeline._local_identity_score("A*", "A*")
        return True
    except ValueError:
        return False


ANY_LETTER = annotationpipeline is not None and scores_any_letter()


def random_pairs():
    r = random.Random(225)
    aa = "ACDEFGHIKLMNPQRSTVWY*"
    return [("".join(r.choice(aa) for _ in range(r.randint(1, 80))),
             "".join(r.choice(aa) for _ in range(r.randint(1, 80)))) for _ in range(300)]


def ul4_pairs():
    models = [str(rec.seq) for rec in SeqIO.parse(UL4, "fasta")]
    return [(a, b) for a in models for b in models]


def digest(scores):
    return hashlib.sha256(",".join("%g" % s for s in scores).encode()).hexdigest()


@unittest.skipUnless(annotationpipeline is not None, "annotationpipeline not importable: %s" % _IMPORT_ERR)
@unittest.skipUnless(ANY_LETTER, "this Biopython's PairwiseAligner can't score '*' (CI's 1.76, #238)")
class LocalIdentityScore(unittest.TestCase):

    def score(self, a, b):
        return annotationpipeline._local_identity_score(a, b)

    def test_fixed_cases(self):
        for (a, b), expected in CASES.items():
            with self.subTest(a=a, b=b):
                self.assertEqual(self.score(a, b), expected)

    def test_an_empty_sequence_scores_zero(self):
        self.assertEqual(self.score("", "MKT"), 0.0)
        self.assertEqual(self.score("MKT", ""), 0.0)

    def test_random_pairs(self):
        self.assertEqual(digest(self.score(a, b) for a, b in random_pairs()), RANDOM_DIGEST)

    def test_every_pair_of_a_locus_models(self):
        self.assertEqual(digest(self.score(a, b) for a, b in ul4_pairs()), UL4_DIGEST)

    def test_the_seq_objects_annotation_passes(self):
        # The call sites pass a translated str and a model's Seq.
        model = next(SeqIO.parse(UL4, "fasta")).seq
        self.assertEqual(self.score(str(model)[:40] + "*", model), 40.0)

    @unittest.skipUnless(pairwise2 is not None, "Bio.pairwise2 gone from this Biopython")
    def test_equals_pairwise2_where_it_still_exists(self):
        localxx = lambda a, b: pairwise2.align.localxx(a, b, score_only=True)   # noqa: E731
        for a, b in list(CASES) + random_pairs() + ul4_pairs()[:500]:
            self.assertEqual(self.score(a, b), localxx(a, b), (a, b))

    def test_annotation_no_longer_uses_pairwise2(self):
        for rel in ("src/scripts/utils/annotationpipeline.py", "src/scripts/assembly/utils/joinScaffolds.py",
                    "src/scripts/assembly/utils/joinScaffolds_careful.py"):
            with open(os.path.join(REPO, rel)) as fh:
                text = fh.read()
            self.assertNotRegex(text, r"import pairwise2|from Bio\.pairwise2|pairwise2\.align", rel)


if __name__ == "__main__":
    unittest.main()
