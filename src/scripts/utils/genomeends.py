"""Check a sample genome's ends against the reference (Merlin) for a missing end (#116).

A **missing end** is sequence the reference has before the genome's first base or after its last:
the genome starts later or ends earlier, because no assembled sequence reached that far. Stage 6
calls `check_ends` on the delivered genome and writes `warning_lines` to logFile.log.

How: HCMV's ends are repeats (TRL at the 5' end, TRS at the 3' end, each with an internal inverted
copy, and the *a* sequence at both), so the genome's ends can't be placed on Merlin directly.
Instead, unique Merlin stretches (anchors) just inside each terminal repeat, reaching REACH bp
inwards, are matched in the genome with tolerance for strain differences. The outermost anchor
found tells how much sequence the genome has beyond it; the **shortfall** is how much less that is
than Merlin has. Ordinary strains differ by a few hundred bp (mostly *a*-sequence copies), so only a
shortfall over THRESHOLD is a missing end.
"""

import collections
import os
import shutil
import tempfile

from toolrunner import ToolError

# Merlin (data/merlinReference/hcmv_genome.fasta, 235,646 bp): TRL is 1-1,324, TRS 233,109-235,646.
REFERENCE = "data/merlinReference/hcmv_genome.fasta"
TRL_END = 1324
TRS_START = 233109

ANCHOR = 500           # anchor length
REACH = 10000          # anchors cover this far inwards from each terminal repeat
MIN_IDENTITY = 85.0    # a match is accepted at this % identity or more...
MIN_MATCH = 400        # ...over at least this many bp of the anchor
THRESHOLD = 1000       # a shortfall over this is a missing end

COMPLETE = "complete"
MISSING = "missing end"
UNCHECKED = "could not check"

# end: "5'" or "3'"; outcome: COMPLETE, MISSING or UNCHECKED; shortfall: bp (None if unchecked);
# reference_position: the Merlin position of the genome's first (5') or last (3') base, if known.
EndCheck = collections.namedtuple("EndCheck", "end outcome shortfall reference_position reason")


def _read_fasta(path):
    with open(path) as fh:
        return "".join(l.strip() for l in fh if not l.startswith(">"))


def _anchors(reference):
    """(name, Merlin start, Merlin end, sequence) for each anchor, 1-based inclusive; outermost first."""
    five = [("a5_%d" % s, s, s + ANCHOR - 1) for s in range(TRL_END + 1, TRL_END + 1 + REACH, ANCHOR)]
    three = [("a3_%d" % e, e - ANCHOR + 1, e) for e in range(TRS_START - 1, TRS_START - 1 - REACH, -ANCHOR)]
    return [[(n, s, e, reference[s - 1:e]) for n, s, e in side] for side in (five, three)]


def _matches(runner, anchors, genome_path, workdir):
    """Best accepted forward-strand match per anchor: name -> (qstart, qend, sstart, send)."""
    query = os.path.join(workdir, "anchors.fasta")
    with open(query, "w") as fh:
        for name, _, _, seq in anchors:
            fh.write(">%s\n%s\n" % (name, seq))
    out = runner.run("blastn", "-query", query, "-subject", genome_path, "-task", "blastn",
                     "-outfmt", "6 qseqid pident length qstart qend sstart send bitscore")
    best = {}
    for line in out.splitlines():
        name, pident, length, qs, qe, ss, se, bits = line.split("\t")
        qs, qe, ss, se = int(qs), int(qe), int(ss), int(se)
        if float(pident) < MIN_IDENTITY or int(length) < MIN_MATCH or se < ss:
            continue
        if name not in best or float(bits) > best[name][0]:
            best[name] = (float(bits), (qs, qe, ss, se))
    return {name: hit for name, (_, hit) in best.items()}


def _outcome(end, shortfall, reference_position):
    outcome = MISSING if shortfall > THRESHOLD else COMPLETE
    return EndCheck(end, outcome, shortfall, reference_position, None)


def check_ends(genome_path, runner):
    """Check both ends of the genome in `genome_path`; returns (5' EndCheck, 3' EndCheck).

    Best effort: the genome is already delivered, so a check that can't run (a tool fails, a file
    can't be read) gives UNCHECKED for both ends instead of raising (#116).
    """
    try:
        return _check_ends(genome_path, runner)
    except ToolError as exc:
        reason = ("%s exited %s" % (exc.tool, exc.returncode) if exc.returncode is not None
                  else "%s not installed" % exc.tool)
    except (OSError, ValueError) as exc:
        reason = "%s: %s" % (type(exc).__name__, exc)
    reason = "the end check failed: " + reason
    return EndCheck("5'", UNCHECKED, None, None, reason), EndCheck("3'", UNCHECKED, None, None, reason)


def _check_ends(genome_path, runner):
    reference = _read_fasta(runner.installation_directory + REFERENCE)
    genome_length = len(_read_fasta(genome_path))
    five_anchors, three_anchors = _anchors(reference)
    workdir = tempfile.mkdtemp(prefix="genomeends_")
    try:
        hits = _matches(runner, five_anchors + three_anchors, genome_path, workdir)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    no_anchor = "no reference anchor found within %d kb of the end" % (REACH // 1000)
    five = EndCheck("5'", UNCHECKED, None, None, no_anchor)
    three = EndCheck("3'", UNCHECKED, None, None, no_anchor)

    # 5' end: the outermost anchor found; the genome position of its first base.
    for name, m_start, _, _ in five_anchors:
        if name in hits:
            qs, _, ss, _ = hits[name]
            g_start = ss - (qs - 1)
            shortfall = (m_start - 1) - (g_start - 1)
            five = _outcome("5'", shortfall, 1 + shortfall)
            break

    # 3' end: the outermost anchor found; the genome position of its last base.
    for name, _, m_end, _ in three_anchors:
        if name in hits:
            _, qe, _, se = hits[name]
            g_end = se + (ANCHOR - qe)
            shortfall = (len(reference) - m_end) - (genome_length - g_end)
            three = _outcome("3'", shortfall, len(reference) - shortfall)
            break

    return five, three


HEADER = "WARNING! Genome ends shorter than the reference (Merlin):\n"


def _line(check):
    if check.outcome == UNCHECKED:
        return "%s end: %s (%s)\n" % (check.end, UNCHECKED, check.reason)
    where = "starts" if check.end == "5'" else "ends"
    return "%s end: %s, about %s bp (genome %s at Merlin ~%s)\n" % (
        check.end, MISSING, "{:,}".format(round(check.shortfall, -2)), where,
        "{:,}".format(round(check.reference_position, -1)))


def warning_lines(checks):
    """logFile.log's block for the ends that aren't complete: a header, then one line per end.
    [] when both ends are complete."""
    lines = [_line(c) for c in checks if c.outcome != COMPLETE]
    return [HEADER] + lines if lines else []


def summary_warnings(checks):
    """The batch summary's phrases for the ends that aren't complete (#123): a missing end with its
    size, an end that could not be checked as "not checked". [] when both ends are complete."""
    phrases = []
    for c in checks:
        if c.outcome == MISSING:
            phrases.append("%s missing end, about %s bp" % (c.end, "{:,}".format(round(c.shortfall, -2))))
        elif c.outcome == UNCHECKED:
            phrases.append("%s end not checked" % c.end)
    return phrases
