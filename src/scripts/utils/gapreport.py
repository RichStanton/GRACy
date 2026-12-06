"""Lines stage 5 (refine assembly) writes to notRefined.txt for a gap it leaves open.

`assemblyQt.py` copies notRefined.txt into logFile.log under "WARNING! The following ranges were
not closed during the assembly refining step:". Each line is `<start>-<end> (<reason>)`.
"""

# A joined piece is spliced in only if it is at least this long (#102). A correct piece spans both
# 1 kb flanks, taken 500 bp out from the gap, so is at least ~3,000 bp plus the gap; pieces of
# 1,601-2,999 bp are still used (#112).
MIN_JOINED_PIECE = 1601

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
