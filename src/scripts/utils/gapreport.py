"""What the assembly says about a gap it leaves open.

Stage 5 (refine assembly) lists each one in notRefined.txt, as `<start>-<end> (<reason>)`, with its
positions in the finalScaffold.fasta beside it, and counts them in logFile.log. Stage 6 rebuilds the
genome's ends, which moves them, so it gives their positions in the genome it delivers, under "WARNING!
1 gap left open. Positions in <sample>_genome.fasta:" in logFile.log (#296).
"""

import re

# A joined piece is spliced in only if it is at least this long (#102), and its ends lie in their
# flanks (splice, #112). Length can't prove a piece right: the sample's real sequence across a gap
# may be much shorter than the gap. This is a first filter against a collapsed join, one with little
# or nothing between its flanks, which the ends check would pass.
MIN_JOINED_PIECE = 1601

# The flanks stage 5 sends the joiners: 1 kb each side of a gap, 500 bp out from it. As 0-based,
# end-exclusive offsets from the gap's start (left) and end (right), the way extractSeqByRange.py
# cuts genome positions start-1500 to start-501 and end+500 to end+1499.
LEFT_FLANK = (-1501, -501)
RIGHT_FLANK = (499, 1499)
END_CHECKED = 100   # bp at each end of a joined piece that must be found in its flank

BOTH_FAILED = "joinScaffolds_careful.py and joinScaffolds.py both failed"

# A gap this close to either genome end isn't tried: the joiners take a 1 kb flank 500 bp out on
# each side of it, and HCMV's ends are repeats (TRL/TRS). It is reported instead (#103).
END_MARGIN = 3000
NEAR_END = "within 3 kb of a genome end, not tried"
# Depth always thins out over a sequence's first and last few bases, where few reads can reach; a
# stretch touching a genome end and shorter than this (less than a read) isn't reported (#103).
EDGE_TAPER = 100


def not_closed_line(start, end, reason):
    """The notRefined.txt line for the gap from `start` to `end`, left open because of `reason`."""
    return "%s-%s (%s)\n" % (start, end, reason)


def near_end(start, end, genome_length):
    """Whether the gap from `start` to `end` is too close to a genome end for stage 5 to try."""
    return start <= END_MARGIN or end >= genome_length - END_MARGIN


def edge_taper(start, end, genome_length):
    """Whether the gap from `start` to `end` is just reads running out at a genome end: it touches
    the first or last base and is shorter than EDGE_TAPER. Every genome has these, so stage 5
    skips them without a report (#103)."""
    touches_end = start <= 1 or end >= genome_length
    return touches_end and end - start + 1 < EDGE_TAPER


def too_short_reason(piece_length, joiner):
    """Why a joined piece made by `joiner` can't be used, or None if it is long enough."""
    if piece_length >= MIN_JOINED_PIECE:
        return None
    return "%s's joined piece is %d bp, too short to use" % (joiner, piece_length)


def splice(genome, piece, start, end, joiner):
    """Splice a joined piece made by `joiner` across the gap from `start` to `end`.

    Returns (new genome, None), or (None, reason) if the piece's first END_CHECKED bp don't begin
    inside the left flank or its last END_CHECKED bp don't end inside the right one (#112). They are
    looked for only there: a match elsewhere (an end not found, or found in a repeat copy) used to
    scramble the genome, or delete or duplicate everything between that copy and the gap.
    """
    start, end = int(start), int(end)
    left = (start + LEFT_FLANK[0], start + LEFT_FLANK[1])
    right = (end + RIGHT_FLANK[0], end + RIGHT_FLANK[1])
    head, tail = piece[:END_CHECKED], piece[-END_CHECKED:]
    first = genome.find(head, max(left[0], 0), left[1] + len(head) - 1)      # begins in the left flank
    last = genome.find(tail, max(right[0] - len(tail) + 1, 0), right[1])      # ends in the right flank
    if first == -1 and last == -1:
        problem = "neither starts nor ends in its flanks"
    elif first == -1:
        problem = "doesn't start in the left flank"
    elif last == -1:
        problem = "doesn't end in the right flank"
    else:
        return genome[:first] + piece + genome[last + len(tail):], None
    return None, "%s's joined piece %s, not used" % (joiner, problem)


# A gap is placed in the delivered genome by the PLACED_BY bp beside it, which must be there exactly once;
# if they aren't (a corrected base, a rebuilt end, a repeat), by those next to them, and so on until
# PLACE_WITHIN bp out (#296). In Merlin, only 100-mers within about 500 bp of the two ends occur twice.
PLACED_BY = 100
PLACE_WITHIN = 3000
NOT_PLACED = "position not found in the delivered genome; "


def _only_match(piece, genome):
    """Where `piece` starts in `genome`, or None unless it is there exactly once. One with an N doesn't
    count: a block of N can match any other."""
    if "N" in piece:
        return None
    at = genome.find(piece)
    return at if at != -1 and genome.find(piece, at + 1) == -1 else None


def _new_start(stage5, delivered, start):
    """The gap's first base in `delivered` (1-based), from the sequence before it, or None."""
    for out in range(0, PLACE_WITHIN, PLACED_BY):
        end = start - 1 - out
        if end < PLACED_BY:
            return None
        at = _only_match(stage5[end - PLACED_BY:end], delivered)
        if at is not None:
            return at + PLACED_BY + out + 1
    return None


def _new_end(stage5, delivered, end):
    """The gap's last base in `delivered` (1-based), from the sequence after it, or None."""
    for out in range(0, PLACE_WITHIN, PLACED_BY):
        first = end + out
        if first + PLACED_BY > len(stage5):
            return None
        at = _only_match(stage5[first:first + PLACED_BY], delivered)
        if at is not None:
            return at - out
    return None


def delivered_positions(stage5, delivered, gaps):
    """notRefined.txt's lines (`gaps`), each with its position in the `delivered` sequence in place of the
    one in `stage5`, the finalScaffold.fasta they were written for (#296). With only one side of a gap
    found, its length in stage 5 gives an "about" position; with neither, or the two in the wrong order,
    the line says so and keeps stage 5's. Every gap keeps its line: failing to place one never hides it."""
    stage5, delivered = stage5.upper(), delivered.upper()
    lines = []
    for gap in gaps:
        read = re.match(r"(\d+)-(\d+) (\(.*\))$", gap.rstrip("\n"))
        if not read:
            lines.append(NOT_PLACED + gap.rstrip("\n") + "\n")
            continue
        start, end, reason = int(read.group(1)), int(read.group(2)), read.group(3)
        first, last = _new_start(stage5, delivered, start), _new_end(stage5, delivered, end)
        about = "about " if first is None or last is None else ""
        if first is None and last is not None:
            first = max(last - (end - start), 1)
        elif last is None and first is not None:
            last = min(first + (end - start), len(delivered))
        if first is None or first > last:
            lines.append("%s%d-%d in 5_refineAssembly/finalScaffold.fasta %s\n" % (NOT_PLACED, start, end, reason))
        else:
            lines.append("%s%d-%d %s\n" % (about, first, last, reason))
    return lines


def stage5_line(count):
    """Stage 5's line in logFile.log for its `count` gaps left open. It has no positions, as stage 6 may
    move them, but is there if stage 6 fails or is off (#296)."""
    return ("%s (listed in 5_refineAssembly/notRefined.txt, with positions in that folder's "
            "finalScaffold.fasta)\n" % gaps_warning(count))


def warning_lines(genome_name, positions):
    """logFile.log's warning for the gaps at `positions` (delivered_positions' lines) in the delivered
    genome, the file `genome_name`; none for no gaps."""
    if not positions:
        return []
    return ["WARNING! %s. Positions in %s:\n" % (gaps_warning(len(positions)), genome_name)] + positions


def gaps_warning(count):
    """The batch summary's phrase for a sample's `count` gaps left open (#123)."""
    return "%d gap%s left open" % (count, "" if count == 1 else "s")
