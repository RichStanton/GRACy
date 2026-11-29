"""#17 (PR 1): scaffold_builder.py ported from Python 2 must reproduce Python 2's output exactly.

Why this exists
---------------
scaffold_builder.py (third-party Scaffold_builder v2.2) ran on the end-of-life Python 2 env. The
port to Python 3 (ADR-0005 decision 5) keeps Python 2 semantics where Python 3 differs silently:

* integer `/` floors in Python 2 (the N50 median; the report's "Average length");
* `round()` rounds halves AWAY FROM ZERO in Python 2, to even in Python 3;
* `str(float)` gives 12 significant digits plus ".0" in Python 2 (repr in Python 3).

These tests pin those rules, and compare a full run against outputs recorded from the Python 2
original (tests/fixtures/scaffold_builder/), so they run without any Python 2 interpreter.
"""

import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UTILS = os.path.join(REPO, "src", "scripts", "assembly", "utils")


def load_helpers():
    """Import scaffold_builder's Python 2 compatibility helpers without running the script."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("sb_compat", os.path.join(UTILS, "py2compat.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Py2RoundAndStr(unittest.TestCase):
    """Expected values are what Python 2.7 prints for `str(round(x, 2))`."""

    def setUp(self):
        self.c = load_helpers()

    def check(self, x, expected):
        self.assertEqual(self.c.py2_str(self.c.py2_round(x, 2)), expected, "x=%r" % (x,))

    def test_halves_round_away_from_zero(self):
        self.check(0.125, "0.13")        # Python 3: 0.12
        self.check(2.5, "2.5")
        self.check(-0.125, "-0.13")      # away from zero, not up

    def test_uses_the_exact_binary_value(self):
        self.check(2.675, "2.67")        # 2.675 is really 2.67499999... in binary, in both

    def test_integral_floats_print_with_dot_zero(self):
        self.check(7264.0, "7264.0")
        self.check(float(21794 // 3), "7264.0")   # Python 2's int division, then round

    def test_twelve_significant_digits(self):
        self.assertEqual(self.c.py2_str(1.0 / 3), "0.333333333333")   # repr would be 0.3333333333333333
        self.assertEqual(self.c.py2_str(123456.789), "123456.789")


PY2 = os.path.join(REPO, "src", "conda2", "bin", "python")

# Recorded once from real Python 2.7 (64-bit, hash randomisation off): iteration order of a dict
# built by inserting these keys in this order, then deleting "NODE_3". Lets CI check without Py2.
RECORDED_KEYS = ["NODE_%d_length_%d_cov_%.6f" % (i, 1000 + 37 * i, 10.5 + i) for i in range(1, 13)]


class Py2DictOrder(unittest.TestCase):
    """Some outputs list contigs in dict iteration order, which Python 2 took from its hash table."""

    def setUp(self):
        self.c = load_helpers()

    def test_matches_recorded_python2_order(self):
        d = self.c.Py2Dict()
        for k in RECORDED_KEYS:
            d[k] = 1
        del d["NODE_3_length_1111_cov_13.500000"]
        with open(os.path.join(REPO, "tests", "fixtures", "scaffold_builder", "py2_dict_order.txt")) as fh:
            self.assertEqual(list(d), fh.read().split())

    def test_still_behaves_as_a_dict(self):
        d = self.c.Py2Dict()
        d["a"] = 1
        d["b"] = 2
        d["a"] = 3            # replacing a value keeps its place
        self.assertEqual(dict(d), {"a": 3, "b": 2})
        self.assertIn("a", d)
        del d["a"]
        self.assertNotIn("a", d)
        self.assertEqual(list(d.keys()), ["b"])

    @unittest.skipUnless(os.path.exists(PY2), "Python 2 env (src/conda2) not installed")
    def test_matches_real_python2_on_random_insert_and_delete_sequences(self):
        import json
        import random
        import subprocess
        rng = random.Random(2017)
        cases = []
        for _ in range(300):
            ops = []
            live = []
            for _ in range(rng.randint(1, 120)):
                if live and rng.random() < 0.25:
                    k = rng.choice(live)
                    live.remove(k)
                    ops.append(["del", k])
                else:
                    k = "NODE_%d_length_%d_cov_%.6f%s" % (rng.randint(1, 400), rng.randint(100, 99999),
                                                         rng.random() * 200, rng.choice(["", "_begin", "_end"]))
                    if k not in live:
                        live.append(k)
                    ops.append(["set", k])
            cases.append(ops)
        script = ("import json,sys\n"
                  "out=[]\n"
                  "for ops in json.load(sys.stdin):\n"
                  "    d={}\n"
                  "    for op,k in ops:\n"
                  "        k=str(k)\n"
                  "        if op=='set': d[k]=1\n"
                  "        else: del d[k]\n"
                  "    out.append(list(d))\n"
                  "json.dump(out,sys.stdout)\n")
        proc = subprocess.run([PY2, "-c", script], input=json.dumps(cases), stdout=subprocess.PIPE,
                              universal_newlines=True, env=dict(os.environ, PYTHONHASHSEED="0"))
        expected = json.loads(proc.stdout)
        for n, (ops, want) in enumerate(zip(cases, expected)):
            d = self.c.Py2Dict()
            for op, k in ops:
                if op == "set":
                    d[k] = 1
                else:
                    del d[k]
            self.assertEqual(list(d), want, "case %d differs from Python 2" % n)


FIXTURES = os.path.join(REPO, "tests", "fixtures", "scaffold_builder")


class PortReproducesPython2Outputs(unittest.TestCase):
    """The ported script, on real stage-3 inputs, must write exactly what the Python 2 original wrote.

    Cases (inputs and outputs recorded from the Python 2 original, 2026-11-29):
      golden - the Merlin golden's centre scaffold (1 contig) vs the 10 kb centre reference
      var    - the merlinVar golden's centre scaffold (14 contigs: 13 lie within another's region)
      full   - the merlinVar stage-2 assembly (9 contigs, 6 ambiguous: their output order is Python
               2's dict order) vs the whole Merlin genome
    nucmer itself isn't ported, so a stand-in replays the recorded coords; everything after it is
    the ported Python under test.
    """

    def run_case(self, case):
        import gzip
        import shutil
        import stat
        import subprocess
        import tempfile
        work = tempfile.mkdtemp(prefix="sb_%s_" % case)
        self.addCleanup(shutil.rmtree, work)
        src = os.path.join(FIXTURES, case)
        os.makedirs(os.path.join(work, "in"))
        for name in os.listdir(os.path.join(src, "in")):
            data = open(os.path.join(src, "in", name), "rb").read()
            if name.endswith(".gz"):
                data, name = gzip.decompress(data), name[:-3]
            open(os.path.join(work, "in", name), "wb").write(data)
        inst = os.path.join(work, "inst")
        os.makedirs(os.path.join(inst, "src", "condaLegacy", "bin"))
        os.symlink(os.path.join(REPO, "src", "scripts"), os.path.join(inst, "src", "scripts"))
        tools = {"nucmer": "touch out.delta",
                 "show-coords": "cat %s" % os.path.join(src, "expected", "sb2.coords")}
        for name, body in tools.items():
            path = os.path.join(inst, "src", "condaLegacy", "bin", name)
            open(path, "w").write("#!/bin/sh\n%s\n" % body)
            os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        run_dir = os.path.join(work, "py3")
        os.makedirs(run_dir)
        proc = subprocess.run([sys.executable, os.path.join(UTILS, "scaffold_builder.py"), inst + "/",
                               "-q", "../in/query.fasta", "-r", "../in/ref.fasta", "-p", "sb2"],
                              cwd=run_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        expected_dir = os.path.join(src, "expected")
        def tree(root):
            out = {}
            for dirpath, _, files in os.walk(root):
                for f in files:
                    rel = os.path.relpath(os.path.join(dirpath, f), root)
                    data = open(os.path.join(dirpath, f), "rb").read()
                    if rel.endswith(".gz"):
                        data, rel = gzip.decompress(data), rel[:-3]
                    out[rel] = data
            return out
        want, got = tree(expected_dir), tree(run_dir)
        self.assertEqual(sorted(got), sorted(want), "different set of output files")
        for rel in sorted(want):
            self.assertEqual(got[rel], want[rel], "%s: %s differs from the Python 2 original" % (case, rel))

    def test_golden_centre_scaffold(self):
        self.run_case("golden")

    def test_merlinvar_centre_scaffold(self):
        self.run_case("var")

    def test_full_assembly_with_ambiguous_contigs(self):
        self.run_case("full")


if __name__ == "__main__":
    unittest.main()
