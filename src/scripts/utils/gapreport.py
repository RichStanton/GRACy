"""Lines stage 5 (refine assembly) writes to notRefined.txt for a gap it leaves open.

`assemblyQt.py` copies notRefined.txt into logFile.log under "WARNING! The following ranges were
not closed during the assembly refining step:". Each line is `<start>-<end> (<reason>)`.
"""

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


def gaps_warning(count):
    """The batch summary's phrase for a sample's `count` gaps left open (#123)."""
    return "%d gap%s left open" % (count, "" if count == 1 else "s")
