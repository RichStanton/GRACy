"""Lines stage 5 (refine assembly) writes to notRefined.txt for a gap it leaves open.

`assemblyQt.py` copies notRefined.txt into logFile.log under "WARNING! The following ranges were
not closed during the assembly refining step:". Each line is `<start>-<end> (<reason>)`.
"""

# A joined piece is spliced in only if it is at least this long (#102). A correct piece spans both
# 1 kb flanks, taken 500 bp out from the gap, so is at least ~3,000 bp plus the gap; pieces of
# 1,601-2,999 bp are still used (#112).
MIN_JOINED_PIECE = 1601

BOTH_FAILED = "joinScaffolds_careful.py and joinScaffolds.py both failed"


def not_closed_line(start, end, reason):
    """The notRefined.txt line for the gap from `start` to `end`, left open because of `reason`."""
    return "%s-%s (%s)\n" % (start, end, reason)


def too_short_reason(piece_length, joiner):
    """Why a joined piece made by `joiner` can't be used, or None if it is long enough."""
    if piece_length >= MIN_JOINED_PIECE:
        return None
    return "%s's joined piece is %d bp, too short to use" % (joiner, piece_length)
