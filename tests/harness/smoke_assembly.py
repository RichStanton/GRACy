#!/usr/bin/env python
"""smoke_assembly.py — end-to-end smoke test of the GRACy assembly pipeline (issue #11).

Runs the *real* current pipeline on the committed `testDataset/` reads and checks that it
completes and produces a non-empty, plausible HCMV genome. This is the safety net the
structural refactors (#12 runner, #14 headless seam, #16 subprocess) lean on: once a
maintainer blesses a golden output, this harness turns a behaviour change into a red test.

It calls the headless pipeline, `assemblypipeline.assemble_batch` (#14, ADR-0007), with no
window and no Qt; with --via-window it runs the batch through the real window instead (#126).
(Before #14 it drove the Qt window offscreen, the only way in then; the goldens were recorded that
way and didn't move when #14 moved the pipeline out of the window.)

Heavy + manual (like tests/harness/verify_install.sh): a full run shells out to bowtie2,
SPAdes, samtools, picard, bcftools on ~130 MB of reads and takes many minutes. It needs the
bundled toolchain (`src/condaApp`, `src/condaTools`, `src/condaSpades`, `src/condaLegacy`) installed. It is NOT part of `unittest
discover`; the fast guard `tests/test_smoke_assembly_harness.py` unit-tests the pure checks
below without running the pipeline.

Usage:
    # Full run (needs the toolchain); prints a fingerprint to bless as the golden:
    bash tests/harness/smoke_assembly.sh
    # or directly:
    src/condaApp/bin/python tests/harness/smoke_assembly.py [--run-dir DIR] [--keep] [--golden FILE]

    # Two deliberate gaps (#58): A must be closed by stage 5, B left open and reported (~8 min, ~9 GB; alone):
    bash tests/harness/smoke_assembly.sh --coverage-gap [--golden tests/expected/smoke_assembly_gap.fingerprint]

    # The coverage-gap reads with Merlin 1,501-2,500 also removed from the assembly reads: stage 6
    # must report a 5' missing end of ~2.5 kb (#116; ~8 min, ~9 GB; alone):
    bash tests/harness/smoke_assembly.sh --missing-end [--golden tests/expected/smoke_assembly_missing_end.fingerprint]

    # The failing-genome batch through the real assembly window, offscreen, on its worker thread:
    # checks the golden, the FAILED marker, the window's "1 of 2" dialog and that it kept ticking (#126):
    bash tests/harness/smoke_assembly.sh --with-failing-genome --via-window --golden tests/expected/smoke_assembly.fingerprint

    # Validate the plausibility/fingerprint checks alone, no toolchain, in seconds:
    python3 tests/harness/smoke_assembly.py --check-only

Exit codes: 0 = pipeline completed and the genome is plausible (and matches the golden if one
was given); 1 = missing/empty/implausible genome or golden mismatch; 2 = harness/setup error.
"""
import argparse
import hashlib
import os
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CONF_TEMPLATE = REPO / "tests" / "fixtures" / "smoke_assembly.conf.template"
READS_DIR = REPO / "testDataset" / "reads"
DEFAULT_RESULTS = REPO / "tests" / "_results"        # gitignored throwaway
PROJECT_NAME = "merlin"                               # must match the conf's Project_name

# --- Plausibility bounds -----------------------------------------------------------------
# HCMV (Merlin) is ~235,646 bp. These are deliberately GENEROUS smoke bounds: their only job
# is to reject an empty / truncated / garbage genome. Exact regression power comes from the
# blessed golden, not from these. A maintainer should tighten them once the real output
# length from a blessed run is known.
MIN_PLAUSIBLE_LEN = 100_000
MAX_PLAUSIBLE_LEN = 260_000
MAX_N_FRACTION = 0.5
DNA_ALPHABET = set("ACGTNacgtn")


# --- Pure checks (no PyQt / no toolchain — unit-tested by the fast guard) -----------------
def read_fasta_seq(path):
    """Concatenated sequence of every record in a FASTA file (newlines/headers stripped)."""
    seq = []
    with open(path) as fh:
        for line in fh:
            if not line.startswith(">"):
                seq.append(line.strip())
    return "".join(seq)


def fingerprint(seq):
    """Stable identity of a genome: length, N content, and a sha256 of the uppercased bases."""
    upper = seq.upper()
    n_count = upper.count("N")
    return {
        "length": len(seq),
        "n_count": n_count,
        "n_fraction": (n_count / len(seq)) if seq else 0.0,
        "sha256": hashlib.sha256(upper.encode()).hexdigest(),
    }


def check_plausible(seq, min_len=MIN_PLAUSIBLE_LEN):
    """Return a list of human-readable problems; empty means the genome looks like a genome."""
    problems = []
    if len(seq) == 0:
        return ["genome is empty"]
    if len(seq) < min_len:
        problems.append("genome too short: %d bp (< %d)" % (len(seq), min_len))
    if len(seq) > MAX_PLAUSIBLE_LEN:
        problems.append("genome too long: %d bp (> %d)" % (len(seq), MAX_PLAUSIBLE_LEN))
    stray = sorted(set(seq) - DNA_ALPHABET)
    if stray:
        problems.append("non-DNA characters present: %r" % stray)
    fp = fingerprint(seq)
    if fp["n_fraction"] > MAX_N_FRACTION:
        problems.append("too many Ns: %.1f%% (> %.0f%%)"
                        % (fp["n_fraction"] * 100, MAX_N_FRACTION * 100))
    return problems


def format_fingerprint(fp):
    return ("length=%d bp  N=%d (%.2f%%)  sha256=%s"
            % (fp["length"], fp["n_count"], fp["n_fraction"] * 100, fp["sha256"]))


def compare_to_golden(seq, golden_path):
    """Return (ok, message) comparing seq's sha256 to a blessed golden fingerprint file.

    The golden file is a one-line fingerprint (see format_fingerprint) written by a maintainer
    from a blessed run. We compare the sha256 token so trivial reformatting can't weaken it.
    """
    golden_text = Path(golden_path).read_text().strip()
    token = "sha256="
    if token not in golden_text:
        return False, "golden file %s has no sha256= token: %r" % (golden_path, golden_text)
    golden_sha = golden_text.split(token, 1)[1].split()[0]
    actual_sha = fingerprint(seq)["sha256"]
    if actual_sha == golden_sha:
        return True, "genome matches golden (sha256=%s)" % actual_sha
    return False, "genome DIFFERS from golden\n  golden: %s\n  actual: %s" % (golden_sha, actual_sha)


# --- Heavy driver (needs PyQt + the toolchain) -------------------------------------------
def resolve_run_dir(run_dir_arg, results_root=DEFAULT_RESULTS):
    """Return the absolute, existing directory a smoke run writes into.

    Absolute because the pipeline chdirs into the conf's directory and then reopens paths
    relative to the original cwd, so a relative --run-dir broke at once.
    With no --run-dir, a new empty directory per run (tests/_results/smoke_assembly_<time>_*),
    so a run can never pick up a previous run's intermediate files.
    """
    if run_dir_arg is None:
        import tempfile
        import time
        results_root = Path(results_root)
        results_root.mkdir(parents=True, exist_ok=True)
        prefix = "smoke_assembly_%s_" % time.strftime("%Y%m%d_%H%M%S")
        return Path(tempfile.mkdtemp(prefix=prefix, dir=str(results_root))).resolve()
    run_dir = Path(run_dir_arg).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir


def render_conf(run_dir, variant_reads=False):
    """Write a run-local .conf from the fixture template, pointing at the testDataset reads.

    `variant_reads` assembles merlinVar_* (Merlin + 4,000 SNPs) instead of merlin_*: unlike the
    plain reads, these make stages 4 and 6 really call and apply variants (#44).
    """
    text = CONF_TEMPLATE.read_text().replace("@READS@", str(READS_DIR))
    if variant_reads:
        for mate in ("1", "2"):
            text = text.replace("Read%s_toAssemble\t%s/merlin_%s.fastq\n" % (mate, READS_DIR, mate),
                                "Read%s_toAssemble\t%s/merlinVar_%s.fastq\n" % (mate, READS_DIR, mate))
    conf_path = run_dir / (PROJECT_NAME + ".conf")
    conf_path.write_text(text)
    return conf_path


# --- Failing-sample mode (#12, ADR-0004): prove per-sample failover end to end -----------
FAILING_PROJECT = "badsample"
TRUNCATE_AT_BYTES = 120      # inside the first FASTQ record of testDataset's merlin reads
FAILING_STAGE = "input check"   # #86: caught before any tool reads the reads
FAILING_ERROR = "error: FastqError: bad_1.fastq: record 1 is incomplete (file ends before its quality line)"


def render_failing_conf(run_dir):
    """A conf for a sample whose reads are cut off inside their first record.

    Since #86 the input check catches them before any tool reads them: the sample fails in stage
    "input check". (Before, prinseq failed on them in stage 1, through its "ERROR:" line, #52.)
    """
    reads_dir = run_dir / "failing_reads"
    reads_dir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for mate in ("1", "2"):
        src = READS_DIR / ("merlin_%s.fastq" % mate)
        dst = reads_dir / ("bad_%s.fastq" % mate)
        with open(str(src), "rb") as fh:
            dst.write_bytes(fh.read(TRUNCATE_AT_BYTES))
        paths[mate] = dst
    text = CONF_TEMPLATE.read_text().replace("@READS@", str(READS_DIR))
    text = text.replace("Project_name\t%s\n" % PROJECT_NAME, "Project_name\t%s\n" % FAILING_PROJECT)
    text = text.replace("Read1_toAssemble\t%s/merlin_1.fastq\n" % READS_DIR, "Read1_toAssemble\t%s\n" % paths["1"])
    text = text.replace("Read2_toAssemble\t%s/merlin_2.fastq\n" % READS_DIR, "Read2_toAssemble\t%s\n" % paths["2"])
    conf_path = run_dir / (FAILING_PROJECT + ".conf")
    conf_path.write_text(text)
    return conf_path


def check_failover(run_dir):
    """Return problems with the failing sample's outcome ([] if the failover behaved)."""
    problems = []
    marker = run_dir / FAILING_PROJECT / "FAILED"
    if not marker.is_file():
        problems.append("no FAILED marker at %s" % marker)
    elif "stage: %s\n" % FAILING_STAGE not in marker.read_text():
        problems.append("FAILED marker doesn't name stage %s (#86):\n%s" % (FAILING_STAGE, marker.read_text()))
    elif FAILING_ERROR not in marker.read_text():
        problems.append("FAILED marker doesn't show the input check's message (#86):\n%s" % marker.read_text())
    if (run_dir / (FAILING_PROJECT + "_genome.fasta")).exists():
        problems.append("the failed sample has a final genome file")
    summary = run_dir / "batch_summary.txt"
    text = summary.read_text() if summary.is_file() else ""
    if "1 of 2 samples completed" not in text or FAILING_PROJECT + ":" not in text:
        problems.append("batch_summary.txt should report 1 of 2 completed with %s failed; got:\n%s"
                        % (FAILING_PROJECT, text or "(missing)"))
    return problems


# --- Coverage-gap mode (#58): two deliberate gaps, to exercise stage 5 end to end ---------
# Glossary (ARCHITECTURE.md): a *gap* is a stretch too few assembly reads cover; stage 5 tries to
# close each one, and it is either closed or left open. Pairs are left out of testDataset's reads
# (names listed by tests/harness/make_coverage_gap_fixture.py, from a bowtie2 alignment to Merlin):
#   A, Merlin 60,001-61,000: from the assembly reads only -> the fill reads should close it;
#   B, Merlin 120,001-121,000: from the fill reads too -> it must be left open.
GAP_LISTS = REPO / "tests" / "fixtures" / "coverage_gap"
MERLIN_FASTA = REPO / "data" / "merlinReference" / "hcmv_genome.fasta"
GAP_WINDOWS = {"A": (60001, 61000), "B": (120001, 121000)}    # 1-based, inclusive, Merlin
FLANK = 200                 # bp of Merlin either side of a window, looked for in the final genome,
FLANK_OFFSET = 500          # this far out: right at a window's edges the final genome isn't Merlin
                            # (run 1: A keeps the fill reads' SNPs there, B's Ns spill past it)
RANGE_TOLERANCE = 2000      # a stage-5 range matches a window within this many bp at each end
ANCHOR_BEFORE = 3000        # a window is placed in the stage-5 input via Merlin this far upstream
CLOSED_BETWEEN = (1900, 2100)   # window (1,000) + 2 x FLANK_OFFSET, +-100
JOINERS = ("joinScaffolds_careful.py", "joinScaffolds.py")
# logFile.log's warning once the genome is delivered, then a line per gap (#296).
GAPS_WARNING = re.compile(r"WARNING! \d+ gaps? left open\. Positions in %s_genome\.fasta:\n((?:.+\n)*)" % PROJECT_NAME)
sys.path.insert(0, str(REPO / "src" / "scripts" / "utils"))
from gapreport import NEAR_END  # noqa: E402  (stage 5's near-end reason, #103)


def fastq_pair_name(header):
    """A FASTQ header's pair name: no '@', no /1 or /2, nothing after whitespace."""
    name = header[1:].split()[0] if header[1:].strip() else ""
    return name[:-2] if name[-2:] in ("/1", "/2") else name


def filter_fastq(src, dst, remove):
    """Copy src to dst without the records whose pair name is in `remove`; return (kept, dropped)."""
    kept = dropped = 0
    with open(str(src)) as fin, open(str(dst), "w") as fout:
        while True:
            record = [fin.readline() for _ in range(4)]
            if not record[0]:
                break
            if fastq_pair_name(record[0]) in remove:
                dropped += 1
            else:
                kept += 1
                fout.write("".join(record))
    return kept, dropped


# #284: reads can be in a folder called anything, so this one has what prinseq and SPAdes can't handle.
GAP_READS_FOLDER = "gap reads (Smith & Jones's; 2026)"


def render_gap_conf(run_dir, reads_dir=READS_DIR, lists_dir=GAP_LISTS, report=print, missing_end=False):
    """Filter testDataset's reads by the committed name lists into <run_dir>/GAP_READS_FOLDER and write a
    conf using them: merlin_* as the assembly reads, merlinVar_* as the fill reads (as usual).
    With `missing_end` (#116), the assembly reads also lose window C's pairs."""
    run_dir = Path(run_dir)
    gap_reads = run_dir / GAP_READS_FOLDER
    gap_reads.mkdir(parents=True, exist_ok=True)
    for stem in ("merlin", "merlinVar"):
        remove = set(Path(lists_dir, stem + "_remove.txt").read_text().split())
        if missing_end and stem == "merlin":
            remove |= set(Path(lists_dir, MISSING_END_LIST).read_text().split())
        for mate in ("1", "2"):
            name = "%s_%s.fastq" % (stem, mate)
            kept, dropped = filter_fastq(Path(reads_dir, name), gap_reads / name, remove)
            report("gap reads : %s kept %d, removed %d" % (name, kept, dropped))
    text = CONF_TEMPLATE.read_text().replace("@READS@", str(gap_reads))
    conf_path = run_dir / (PROJECT_NAME + ".conf")
    conf_path.write_text(text)
    return conf_path


_JOIN_RE = re.compile(r"^\$ .*?\b(joinScaffolds(?:_careful)?\.py) join \S+ \S+ "
                      r"finalScaffold_(\d+)_(\d+)_f\.txt f finalScaffold_(\d+)_(\d+)_f\.txt f ", re.M)


def parse_join_attempts(tools_log):
    """[(joiner, start, end)] for each joiner command in tools.log, in order. Stage 5 names the
    flanks finalScaffold_<start-1500>_<start-500>_f.txt and finalScaffold_<end+500>_<end+1500>_f.txt."""
    return [(m.group(1), int(m.group(2)) + 1500, int(m.group(4)) - 500) for m in _JOIN_RE.finditer(tools_log)]


def joined_name(start, end):
    return "joined_finalScaffold_%d_%d_f.txt_finalScaffold_%d_%d_f.txt" % (start - 1500, start - 500, end + 500, end + 1500)


def flanks(ref, window):
    """Merlin's FLANK bp before and after a window, FLANK_OFFSET bp out from it."""
    start, end = window[0] - 1 - FLANK_OFFSET, window[1] + FLANK_OFFSET
    return ref[start - FLANK:start], ref[end:end + FLANK]


def window_in(seq, ref, window):
    """Where a Merlin window sits in seq: (start, end) shifted by where Merlin's sequence
    ANCHOR_BEFORE bp upstream is found; Merlin's own coordinates if it isn't found."""
    at = window[0] - 1 - ANCHOR_BEFORE
    pos = seq.find(ref[at:at + FLANK])
    shift = (pos - at) if pos >= 0 else 0
    return window[0] + shift, window[1] + shift


def check_gap_positions(run_dir, genome, ref, windows=None):
    """#296: logFile.log gives window B's gap where it is in the genome delivered: its position covers the
    block of N there (or the window, if the genome has bases). One line for each gap in notRefined.txt, none
    over window A. Returns (problems, notes)."""
    windows = windows or GAP_WINDOWS
    sample = Path(run_dir) / PROJECT_NAME
    log, not_refined = sample / "logFile.log", sample / "5_refineAssembly" / "notRefined.txt"
    warnings = GAPS_WARNING.findall(log.read_text()) if log.is_file() else []
    lines = "".join(warnings).splitlines()
    listed = not_refined.read_text().splitlines() if not_refined.is_file() else []
    genome, ref = genome.upper(), ref.upper()
    problems, notes = [], []
    if len(warnings) > 1 or len(lines) != len(listed):
        problems.append("logFile.log has %d gap warnings with %d gaps, but notRefined.txt lists %d (#296)"
                        % (len(warnings), len(lines), len(listed)))
    places = [(int(m.group(1)), int(m.group(2)), l) for l in lines for m in [re.match(r"(\d+)-(\d+) \(", l)] if m]
    a, b = window_in(genome, ref, windows["A"]), window_in(genome, ref, windows["B"])
    for start, end, line in places:
        if start <= a[1] and end >= a[0]:
            problems.append("window A: reported as not closed (logFile.log: %s), but it was" % line)
    blocks = [(m.start() + 1, m.end()) for m in re.finditer("N{50,}", genome)
              if m.start() < b[1] and m.end() >= b[0]] or [b]
    for block in blocks:
        covering = [line for start, end, line in places if start <= block[0] and end >= block[1]]
        if covering:
            notes.append("window B reported as not closed: %s; the gap is at %d-%d in the genome"
                         % ((covering[0],) + block))
        else:
            problems.append("window B: left open at %d-%d in the genome, but logFile.log has no gap there (#296): %s"
                            % (block + (lines or "none listed",)))
    return problems, notes


def check_coverage_gap(run_dir, genome, ref, windows=None, min_len=MIN_PLAUSIBLE_LEN):
    """The coverage-gap checks: the five decided on #58, and #103's (no near-end gap reported). Returns (problems, notes): problems fail
    the run; notes are reported (which joiner closed A, what B holds, how B is reported)."""
    windows = windows or GAP_WINDOWS
    run_dir = Path(run_dir)
    sample = run_dir / PROJECT_NAME
    refine = sample / "5_refineAssembly"
    problems, notes = [], []
    genome, ref = genome.upper(), ref.upper()

    # 1. completes, plausible
    if (sample / "FAILED").exists():
        problems.append("the sample has a FAILED marker:\n%s" % (sample / "FAILED").read_text())
    problems.extend(check_plausible(genome, min_len=min_len))

    # 2. joinScaffolds_careful.py ran for a range matching each window
    tools_log = sample / "tools.log"
    attempts = parse_join_attempts(tools_log.read_text() if tools_log.is_file() else "")
    stage4 = sample / "4_createConsensus" / (PROJECT_NAME + "_genome.fasta")
    stage4_seq = read_fasta_seq(stage4).upper() if stage4.is_file() else ""
    ranges = {}
    for label, window in sorted(windows.items()):
        expected = window_in(stage4_seq, ref, window)
        near = [(s, e) for j, s, e in attempts if j == JOINERS[0]
                and abs(s - expected[0]) <= RANGE_TOLERANCE and abs(e - expected[1]) <= RANGE_TOLERANCE]
        if not near:
            problems.append("%s never ran for a gap at window %s (expected near %d-%d +-%d; attempts: %s)"
                            % (JOINERS[0], label, expected[0], expected[1], RANGE_TOLERANCE, attempts or "none"))
        else:
            ranges[label] = near[0]
            notes.append("window %s: gap %d-%d in the stage-5 input (window expected at %d-%d)"
                         % (label, near[0][0], near[0][1], expected[0], expected[1]))
    others = [a for a in attempts if (a[1], a[2]) not in ranges.values()]
    if others:
        notes.append("other join attempts: %s" % others)

    # 3./4. A closed, B left open
    for label, window in sorted(windows.items()):
        left, right = flanks(ref, window)
        li, ri = genome.find(left), genome.find(right)
        between = genome[li + FLANK:ri] if 0 <= li < ri else None
        rng = ranges.get(label)
        joined = rng is not None and (refine / joined_name(*rng)).exists()
        if label == "A":
            if rng is not None and not joined:
                problems.append("window A: no %s, so stage 5 didn't close it" % joined_name(*rng))
            if between is None:
                problems.append("window A: Merlin's flanks aren't both in the final genome, in order")
            else:
                if not CLOSED_BETWEEN[0] <= len(between) <= CLOSED_BETWEEN[1]:
                    problems.append("window A: %d bp between Merlin's flanks (expected %d-%d)"
                                    % (len(between), CLOSED_BETWEEN[0], CLOSED_BETWEEN[1]))
                if "N" in between:
                    problems.append("window A: %d N between Merlin's flanks" % between.count("N"))
            if joined:
                closer = [j for j, s, e in attempts if (s, e) == rng][-1]
                notes.append("window A closed by %s" % closer)
        else:
            if joined:
                problems.append("window %s: %s exists, but %s must be left open (no fill reads cover it)"
                                % (label, joined_name(*rng), label))
            held = ("%d bp between Merlin's flanks, %d N" % (len(between), between.count("N"))
                    if between is not None else "Merlin's flanks not both found, in order")
            notes.append("window %s left open: the final genome holds %s" % (label, held))

    # 5. splice sanity: every flank exactly once
    for label, window in sorted(windows.items()):
        for side, flank in zip(("left", "right"), flanks(ref, window)):
            count = genome.count(flank)
            if count != 1:
                problems.append("window %s: Merlin's %s flank appears %d times in the final genome (expected once)"
                                % (label, side, count))

    # #99: a gap left open is listed in notRefined.txt, and in logFile.log (#296); a closed one isn't
    not_refined = refine / "notRefined.txt"
    listed = not_refined.read_text().splitlines() if not_refined.is_file() else []
    for label, rng in sorted(ranges.items()):
        prefix = "%d-%d " % rng
        in_list = any(l.startswith(prefix) for l in listed)
        if label == "A":
            if in_list:
                problems.append("window A: reported as not closed (notRefined.txt), but it was")
        elif not in_list:
            problems.append("window %s: left open but not listed in notRefined.txt (#99)" % label)
    more_problems, more_notes = check_gap_positions(run_dir, genome, ref, windows)
    problems += more_problems
    notes += more_notes

    # #103: the genome's first and last few bases always thin out; stage 5 skips those edge tapers.
    # A Merlin-length genome with every end covered has no near-end gap, so none may be reported.
    for line in listed:
        if NEAR_END in line:
            problems.append("near-end gap reported: %s (this run has none; an edge taper must be "
                            "skipped, not reported, #103)" % line)
    return problems, notes


# --- Missing-end mode (#116, #122) -------------------------------------------------------------
# Glossary: a *missing end* is reference sequence beyond the genome's first or last base. The
# coverage-gap reads with window C (Merlin 1,501-2,500) also removed from the assembly reads gave
# one at the 5' end (#116: reported, about 2.5 kb). Since #122 stage 6 retries the end with the fill
# reads, which cover it: the 5' end is rebuilt from them (logFile.log says so), so no missing end is
# reported, and the sample completes. By the fixture's design the fill reads are merlinVar's, so that
# end carries merlinVar's SNPs. Every other run must report no missing end either.
MISSING_END_LIST = "merlin_missing_end_remove.txt"
from genomeends import HEADER as MISSING_END_HEADER  # noqa: E402
FROM_FILL_LINE = "%s end rebuilt from the fill reads (the assembly reads didn't reach it)"


def _end_report(run_dir):
    """logFile.log's missing-end lines (stage 6, #116), or [] if it has none."""
    log = Path(run_dir) / PROJECT_NAME / "logFile.log"
    text = log.read_text() if log.is_file() else ""
    if MISSING_END_HEADER not in text:
        return []
    block = text.split(MISSING_END_HEADER, 1)[1].splitlines()
    return [l for l in block if l.startswith(("5' end:", "3' end:"))]


def check_no_missing_end(run_dir):
    """For every run but --missing-end: its genome has both ends, so nothing may be reported."""
    return ["logFile.log reports %s (this run has no missing end, #116)" % l for l in _end_report(run_dir)]


def check_missing_end(run_dir):
    """The --missing-end checks (#122): the 5' end rebuilt from the fill reads, no missing end
    reported, the sample completed. Returns (problems, notes)."""
    problems, notes = [], []
    if (Path(run_dir) / PROJECT_NAME / "FAILED").exists():
        problems.append("the sample has a FAILED marker: it must complete, not fail")
    log = Path(run_dir) / PROJECT_NAME / "logFile.log"
    text = log.read_text() if log.is_file() else ""
    five, three = FROM_FILL_LINE % "5'", FROM_FILL_LINE % "3'"
    if five in text.splitlines():
        notes.append("logFile.log: " + five)
    else:
        problems.append("logFile.log has no line '%s' (window C removes Merlin 1,501-2,500 from the "
                        "assembly reads; the fill reads cover it)" % five)
    if three in text.splitlines():
        problems.append("logFile.log says 3' end rebuilt from the fill reads (only the 5' end lacks assembly reads)")
    problems.extend("logFile.log reports %s (the 5' end should be rebuilt, #122)" % l for l in _end_report(run_dir))
    return problems, notes


# --- Low-coverage stretches (#297) ------------------------------------------------------------
def check_low_coverage(folder, genome, ref=None, sample=PROJECT_NAME):
    """The two files beside a delivered `genome`: <sample>_lowCoverage.bed, and a masked copy with the
    listed stretches as N and nothing else changed. The list is empty, or, for the runs with window B
    (`ref` given, Merlin's sequence), one stretch that covers B's block of N. Window A, closed with the fill
    reads, mustn't be listed. Returns (problems, notes)."""
    bed, masked = Path(folder) / (sample + "_lowCoverage.bed"), Path(folder) / (sample + "_genome_masked.fasta")
    missing = [p.name for p in (bed, masked) if not p.is_file()]
    if missing:
        return ["not in the batch folder: %s (#297)" % ", ".join(missing)], []
    problems, genome = [], genome.upper()
    stretches = [(int(f[1]), int(f[2])) for f in (l.split("\t") for l in bed.read_text().splitlines())]
    expected = genome
    for start, end in stretches:
        expected = expected[:start] + "N" * (end - start) + expected[end:]
    if read_fasta_seq(masked).upper() != expected:
        problems.append("%s isn't the genome with the listed stretches as N (#297)" % masked.name)
    if ref is None:
        if stretches:
            problems.append("%s lists %s, but this run's reads cover every base (#297)" % (bed.name, stretches))
        return problems, ["low coverage: nothing listed"] if not problems else []
    block = max(re.finditer("N+", genome), key=lambda m: m.end() - m.start(), default=None)
    if len(stretches) != 1 or block is None or not (stretches[0][0] <= block.start() and stretches[0][1] >= block.end()):
        problems.append("%s lists %s, expected window B alone, around the genome's N at %s (#297)"
                        % (bed.name, stretches, block and block.span()))
    return problems, ["low coverage: window B listed, %d-%d (BED)" % s for s in stretches]


# --- Batch summary (#123): a completed sample's warnings ------------------------------------
# merlin's phrases under "Completed with warnings:", as a pattern; None: it must have none.
# Window B: a gap left open, and bases few reads cover (#297).
SUMMARY_GAP = r"1 gap left open; 1,\d\d\d bases \(0\.\d%\) covered by fewer than 10 reads"
SUMMARY_MISSING_END = SUMMARY_GAP   # window B; window C's end is rebuilt from the fill reads (#122)
WARNINGS_HEADER = "Completed with warnings:"


def check_summary(run_dir, expected):
    """batch_summary.txt's warnings for merlin must match `expected` exactly (a regex), or be absent
    when `expected` is None. Returns problems."""
    summary = Path(run_dir) / "batch_summary.txt"
    if not summary.is_file():
        return ["no batch_summary.txt in %s" % run_dir]
    text = summary.read_text()
    section = text.split(WARNINGS_HEADER, 1)[1] if WARNINGS_HEADER in text else ""
    line = next((l.strip() for l in section.splitlines() if l.strip().startswith(PROJECT_NAME + ":")), None)
    if expected is None:
        if "with warnings" in text or line is not None:
            return ["batch_summary.txt reports warnings, but this run has none (#123):\n%s" % text]
        return []
    pattern = r"%s: %s \(see \S+/%s/logFile\.log\)$" % (PROJECT_NAME, expected, PROJECT_NAME)
    if line is None:
        return ["batch_summary.txt has no %s line under '%s' (expected %r, #123):\n%s"
                % (PROJECT_NAME, WARNINGS_HEADER, expected, text)]
    if not re.match(pattern, line):
        return ["batch_summary.txt's warnings for %s are %r, expected %r (#123)" % (PROJECT_NAME, line, expected)]
    if "1 with warnings." not in text.splitlines()[0]:
        return ["batch_summary.txt's first line doesn't count 1 sample with warnings: %r" % text.splitlines()[0]]
    return []


# --- Stage time lines (#128) --------------------------------------------------------------------
STAGE_NAMES = ("Quality filtering", "De novo assembly", "Scaffolding", "First consensus calling",
               "Assembly sequence refining", "Second consensus calling")   # all six run in every smoke run
_TIME_LINE = re.compile(r"(%s) (started|ended) at \d\d:\d\d" % "|".join(STAGE_NAMES))


def check_stage_times(log_text):
    """Every `<stage> started at HH:MM` / `ended at HH:MM` line in logFile.log ends straight after its
    time (before #128 some ran into the next line), and each stage has both. Returns problems."""
    problems, seen = [], set()
    for line in log_text.splitlines():
        if not re.search(r"\b(started|ended|finishes) at \d\d:\d\d", line):
            continue
        match = _TIME_LINE.fullmatch(line)
        if match:
            seen.add(match.groups())
        else:
            problems.append("logFile.log line isn't a stage time line on its own: %r" % line)
    for stage in STAGE_NAMES:
        for word in ("started", "ended"):
            if (stage, word) not in seen:
                problems.append("logFile.log has no '%s %s at HH:MM' line" % (stage, word))
    return problems


# --- Intermediate files (#129): what "Leave intermediate files: No" leaves --------------------
import intermediates  # noqa: E402
REMOVED_LINE = "Intermediate files removed: "
SAMPLE_FILES = ("logFile.log", "tools.log", "{name}.conf")   # outside the stage folders: never removed


def _files_under(root):
    root = Path(root)
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() or p.is_symlink())


def check_intermediates(run_dir, failed=None):
    """merlin's folder must hold exactly the keep-list and its log the removal line; the sample
    `failed`, if given, must not have been cleaned. Returns problems."""
    problems = []
    sample = Path(run_dir) / PROJECT_NAME
    expected = sorted([n.format(name=PROJECT_NAME) for n in SAMPLE_FILES]
                      + ["%s/%s" % (folder, n.format(name=PROJECT_NAME))
                         for folder, names in intermediates.KEEP.items() for n in names])
    found = _files_under(sample)
    problems += ["intermediate file left in %s: %s" % (PROJECT_NAME, n) for n in found if n not in expected]
    problems += ["kept file missing from %s: %s" % (PROJECT_NAME, n) for n in expected if n not in found]
    log = sample / "logFile.log"
    if not log.is_file() or REMOVED_LINE not in log.read_text():
        problems.append("%s's logFile.log has no '%s...' line (#129)" % (PROJECT_NAME, REMOVED_LINE))
    if failed is not None:
        failed_log = Path(run_dir) / failed / "logFile.log"
        if failed_log.is_file() and REMOVED_LINE in failed_log.read_text():
            problems.append("the failed sample %s was cleaned; it must keep everything (#129)" % failed)
    return problems


# --- Through the window (#126): the batch on the window's worker thread --------------------------
ASSEMBLY_WINDOW = REPO / "src" / "scripts" / "assembly" / "assemblyQt.py"
TICK_MS = 50          # a timer on the window's (GUI) thread ticks this often while the batch runs
MAX_FROZEN_S = 2.0    # the longest the window may go without a tick: it repaints and answers


def check_window(window):
    """What the window reported for a --with-failing-genome --via-window run: its end-of-batch dialog
    says 1 of 2 completed, as a warning, and its timer kept ticking (#126). Returns problems."""
    problems = []
    dialog = window.get("dialog")
    if dialog is None:
        problems.append("the window showed no end-of-batch dialog")
    elif dialog[:2] != ["Warning", "Assembly finished"] or "1 of 2 samples completed" not in dialog[2]:
        problems.append("the window's dialog is %r, expected a Warning 'Assembly finished' saying "
                        "'1 of 2 samples completed'" % (dialog,))
    if window.get("max_gap", float("inf")) > MAX_FROZEN_S:
        problems.append("the window froze: its timer went %.1f s without a tick (at most %.1f s allowed; "
                        "%d ticks in all)" % (window.get("max_gap", float("inf")), MAX_FROZEN_S,
                                              window.get("ticks", 0)))
    return problems


def _batch_through_window(confs, keep_intermediate, window):
    """Run the batch as a user would: the confs picked in the real assembly window, the smoke settings
    chosen in its dropdowns, Run pressed, and Qt's event loop running until the end-of-batch dialog.
    Fills `window` with that dialog (icon name, title, text) and how steadily the GUI thread ticked."""
    import importlib.util
    import time
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    spec = importlib.util.spec_from_file_location("assemblyQt", str(ASSEMBLY_WINDOW))
    qt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(qt)
    box = qt.QMessageBox
    app = qt.QtWidgets.QApplication.instance() or qt.QtWidgets.QApplication([])
    icons = {box.Information: "Information", box.Warning: "Warning", box.Critical: "Critical"}
    window["dialog"] = None

    def record(msg):   # the first dialog ends the run, as clicking OK on it would end the user's wait
        window["dialog"] = [icons.get(msg.icon(), str(msg.icon())), msg.windowTitle(), msg.text()]
        app.quit()
        return 0
    box.exec_ = record

    form = qt.QtWidgets.QWidget()
    ui = qt.Ui_Form()
    ui.setupUi(form, str(REPO) + "/")
    for combo, text in ((ui.numThreadsCombo, "4"), (ui.memoryCombo, "8"),
                        (ui.intermediateFilesCombo, "Yes" if keep_intermediate else "No")):
        combo.setCurrentText(text)
        if combo.currentText() != text:
            raise RuntimeError("the window's %s has no %r" % (combo.objectName(), text))
    ui.confFiles = list(confs)          # what its file dialog does when the confs are picked
    for conf in confs:
        ui.selectedFilesArea.append(os.path.basename(conf))
    form.show()

    ticks = []
    timer = qt.QtCore.QTimer()
    timer.timeout.connect(lambda: ticks.append(time.monotonic()))
    timer.start(TICK_MS)
    qt.QtCore.QTimer.singleShot(0, ui.runButton.click)
    here = os.getcwd()
    try:
        app.exec_()
    finally:
        os.chdir(here)   # the window moves into the batch folder at the end; the harness's paths are relative
    timer.stop()
    window["ticks"] = len(ticks)
    window["max_gap"] = max((b - a for a, b in zip(ticks, ticks[1:])), default=float("inf"))


def run_pipeline(run_dir, with_failing_sample=False, variant_reads=False, coverage_gap=False, missing_end=False,
                 window=None):
    """Run the real assembly pipeline headless and return the produced genome's sequence.

    Calls `assemblypipeline.assemble_batch` directly (#14), with the run settings the smoke runs
    have always used (4 threads, 8 GB) and the run directory as the batch folder. Intermediate files
    are removed (#129) except in the coverage-gap run, whose checks read stage 5's joined pieces. Returns the genome sequence (str). Raises RuntimeError if the merlin sample didn't
    deliver its `<project>_genome.fasta`. With `with_failing_sample`, a sample that must fail runs
    first in the same batch (see render_failing_conf). With `window`, a dict, the batch runs through
    the real assembly window instead (#126), which fills it in (see _batch_through_window).
    """
    import assemblyconf
    import assemblypipeline

    if coverage_gap or missing_end:
        conf_path = render_gap_conf(run_dir, missing_end=missing_end)
    else:
        conf_path = render_conf(run_dir, variant_reads=variant_reads)
    confs = [str(conf_path)]
    if with_failing_sample:
        confs.insert(0, str(render_failing_conf(run_dir)))
    settings = assemblypipeline.RunSettings(threads=4, memory_gb=8, keep_intermediate=coverage_gap,
                                            installation_directory=str(REPO) + "/", batch_dir=str(run_dir))
    if window is not None:
        _batch_through_window(confs, coverage_gap, window)
        genome = Path(run_dir) / (PROJECT_NAME + "_genome.fasta")   # delivered to the batch folder
        if not genome.exists():
            raise RuntimeError("the window's batch delivered no genome for %s (dialog: %r)"
                               % (PROJECT_NAME, window.get("dialog")))
        return read_fasta_seq(str(genome))
    results = assemblypipeline.assemble_batch(assemblyconf.load_all(confs), settings)

    merlin = next(r for r in results if r.name == PROJECT_NAME)
    if not merlin.ok:
        raise RuntimeError("sample %s FAILED in stage %s: %s (see %s)"
                           % (PROJECT_NAME, merlin.stage, merlin.reason, merlin.marker))
    if merlin.genome is None or not Path(merlin.genome).exists():
        raise RuntimeError("pipeline finished but delivered no genome for %s (see logFile.log under %s)"
                           % (PROJECT_NAME, Path(run_dir) / PROJECT_NAME))
    return read_fasta_seq(merlin.genome)


# --- CLI ---------------------------------------------------------------------------------
def _self_check():
    """Exercise the pure checks on synthetic genomes — proves the harness's own logic without
    needing the toolchain. Mirrors the fast unittest guard; handy as a standalone sanity run."""
    good = "ACGT" * (MIN_PLAUSIBLE_LEN // 4 + 10)
    assert check_plausible(good) == [], "a plausible genome must pass"
    assert check_plausible("") == ["genome is empty"]
    assert check_plausible("ACGTX" * 40000), "stray characters must be rejected"
    assert check_plausible("ACGT" * 10), "a tiny genome must be rejected as too short"
    assert fingerprint("ACGT")["sha256"] == fingerprint("acgt")["sha256"], "case-insensitive"
    print("self-check OK — plausibility and fingerprint logic behave")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check-only", action="store_true",
                        help="validate the plausibility/fingerprint logic and exit (no pipeline)")
    parser.add_argument("--run-dir", type=Path, default=None,
                        help="working directory for the run (default: a fresh dir under tests/_results)")
    parser.add_argument("--golden", type=Path, default=None,
                        help="a blessed fingerprint file to compare against (regression mode)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--with-failing-genome", action="store_true",
                      help="run a two-sample batch whose first sample must fail (truncated reads); "
                           "check it is marked FAILED and the good sample still completes (#12)")
    mode.add_argument("--variant-reads", action="store_true",
                      help="assemble merlinVar_* (Merlin + 4,000 SNPs) instead of merlin_*; compare "
                           "with --golden tests/expected/smoke_assembly_var.fingerprint (#44)")
    mode.add_argument("--coverage-gap", action="store_true",
                      help="assemble reads with two deliberate gaps (A closable, B not) and check stage 5 "
                           "closes A and leaves B open and reported (#58, #99); ~8 min, ~9 GB, run it alone")
    mode.add_argument("--missing-end", action="store_true",
                      help="the coverage-gap reads with Merlin 1,501-2,500 also removed from the assembly "
                           "reads; check stage 6 reports a 5' missing end of ~2.5 kb (#116); ~8 min, ~9 GB, alone")
    parser.add_argument("--via-window", action="store_true",
                        help="with --with-failing-genome: run the batch through the real assembly window, "
                             "offscreen, and check its dialog and that it stayed responsive (#126)")
    parser.add_argument("--keep", action="store_true",
                        help="keep the run directory (default: kept anyway; reserved for future cleanup)")
    args = parser.parse_args(argv)

    if args.check_only:
        return _self_check()
    if args.via_window and not args.with_failing_genome:
        parser.error("--via-window checks the --with-failing-genome batch's dialog; give both")

    if not READS_DIR.is_dir():
        print("FATAL: testDataset reads not found at %s" % READS_DIR, file=sys.stderr)
        return 2

    run_dir = resolve_run_dir(args.run_dir)
    print("run dir   : %s" % run_dir)
    print("reads     : %s" % READS_DIR)
    print("running the assembly pipeline (this takes several minutes)...", flush=True)

    window = {} if args.via_window else None
    try:
        seq = run_pipeline(run_dir, with_failing_sample=args.with_failing_genome,
                           variant_reads=args.variant_reads, coverage_gap=args.coverage_gap,
                           missing_end=args.missing_end, window=window)
    except Exception as exc:   # noqa: BLE001 — top-level harness boundary; report and fail
        print("FATAL: pipeline did not complete: %s" % exc, file=sys.stderr)
        return 1

    if args.with_failing_genome:
        problems = check_failover(run_dir)
        if problems:
            print("\nFAILOVER check FAILED:", file=sys.stderr)
            for p in problems:
                print("  - %s" % p, file=sys.stderr)
            return 1
        print("\nfailover  : ok (%s marked FAILED at stage %s, no genome; batch summary 1 of 2)"
              % (FAILING_PROJECT, FAILING_STAGE))

    if window is not None:
        problems = check_window(window)
        if problems:
            print("\nWINDOW check FAILED:", file=sys.stderr)
            for p in problems:
                print("  - %s" % p, file=sys.stderr)
            return 1
        print("window    : ok (dialog '%s', 1 of 2; GUI timer ticked %d times, longest gap %.2f s)"
              % (window["dialog"][1], window["ticks"], window["max_gap"]))

    fp = fingerprint(seq)
    print("\ngenome    : %s" % (run_dir / (PROJECT_NAME + "_genome.fasta")))
    print("fingerprint: %s" % format_fingerprint(fp))

    problems = check_plausible(seq)
    if problems:
        print("\nIMPLAUSIBLE genome:", file=sys.stderr)
        for p in problems:
            print("  - %s" % p, file=sys.stderr)
        return 1
    print("plausible : yes (within smoke bounds)")

    if args.coverage_gap:
        problems, notes = check_coverage_gap(run_dir, seq, read_fasta_seq(str(MERLIN_FASTA)))
        print("\ncoverage gap:")
        for n in notes:
            print("  - %s" % n)
        if problems:
            print("\nCOVERAGE-GAP check FAILED:", file=sys.stderr)
            for p in problems:
                print("  - %s" % p, file=sys.stderr)
            return 1
        print("coverage gap: ok (A closed, B left open and reported, flanks once each, no near-end gap reported)")

    if args.missing_end:
        problems, notes = check_missing_end(run_dir)
        # Stage 6 adds about 2.5 kb at the start here, so stage 5's positions are wrong for the genome (#296).
        more_problems, more_notes = check_gap_positions(run_dir, seq, read_fasta_seq(str(MERLIN_FASTA)))
        problems += more_problems
        notes += more_notes
        print("\nmissing end:")
        for n in notes:
            print("  - %s" % n)
        if problems:
            print("\nMISSING-END check FAILED:", file=sys.stderr)
            for p in problems:
                print("  - %s" % p, file=sys.stderr)
            return 1
        print("missing end: ok (5' end rebuilt from the fill reads; no missing end reported; sample completed)")
    else:
        problems = check_no_missing_end(run_dir)
        if problems:
            print("\nMISSING END reported, but this run has none:", file=sys.stderr)
            for p in problems:
                print("  - %s" % p, file=sys.stderr)
            return 1
        print("genome ends: ok (no missing end reported)")

    with_b = args.coverage_gap or args.missing_end
    problems, notes = check_low_coverage(run_dir, seq, read_fasta_seq(str(MERLIN_FASTA)) if with_b else None)
    for n in notes:
        print(n)
    if problems:
        print("\nLOW COVERAGE check FAILED:", file=sys.stderr)
        for p in problems:
            print("  - %s" % p, file=sys.stderr)
        return 1

    if args.coverage_gap:
        print("intermediate files: kept (this run keeps them for its stage 5 checks)")
    else:
        problems = check_intermediates(run_dir, failed=FAILING_PROJECT if args.with_failing_genome else None)
        if problems:
            print("\nINTERMEDIATE FILES check FAILED:", file=sys.stderr)
            for p in problems:
                print("  - %s" % p, file=sys.stderr)
            return 1
        removed = next(l for l in (run_dir / PROJECT_NAME / "logFile.log").read_text().splitlines()
                       if REMOVED_LINE in l)
        print("intermediate files: ok (exactly the keep-list left; %s)" % removed.split(REMOVED_LINE, 1)[1])

    problems = check_stage_times((run_dir / PROJECT_NAME / "logFile.log").read_text())
    if problems:
        print("\nSTAGE TIME LINES check FAILED:", file=sys.stderr)
        for p in problems:
            print("  - %s" % p, file=sys.stderr)
        return 1
    print("stage times: ok (each of the six stages has its started at / ended at lines)")

    expected = (SUMMARY_GAP if args.coverage_gap else SUMMARY_MISSING_END if args.missing_end else None)
    problems = check_summary(run_dir, expected)
    if problems:
        print("\nBATCH SUMMARY check FAILED:", file=sys.stderr)
        for p in problems:
            print("  - %s" % p, file=sys.stderr)
        return 1
    if expected:
        text = (run_dir / "batch_summary.txt").read_text()
        print("batch summary: ok (%s)" % next(l.strip() for l in text.split(WARNINGS_HEADER, 1)[1].splitlines()
                                              if l.strip().startswith(PROJECT_NAME + ":")))
    else:
        print("batch summary: ok (no warnings)")

    if args.golden:
        ok, msg = compare_to_golden(seq, args.golden)
        print("\n%s" % msg)
        return 0 if ok else 1

    print("\nNo golden supplied. If this genome is correct, bless it as the regression baseline:")
    golden = "tests/expected/smoke_assembly%s.fingerprint" % (
        "_var" if args.variant_reads else "_gap" if args.coverage_gap
        else "_missing_end" if args.missing_end else "")
    print("  echo '%s' > %s" % (format_fingerprint(fp), golden))
    print("then re-run with --golden %s to lock it in." % golden)
    return 0


if __name__ == "__main__":
    sys.exit(main())
