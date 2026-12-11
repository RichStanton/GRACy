"""Stage 6's rebuild of one genome end, retried with the fill reads (#122). Stdlib only.

completeGenome2.py rebuilds each end from the internal copy of the terminal repeat: the joiner
(joinScaffolds_careful.py) extends from it with reads, and the joined piece is fused onto the genome.
The first attempt uses the quality-filtered assembly reads, as before #122. If it fails, at either of
its two points (no joined piece, or a piece that can't be fused on), the raw fill reads are tried,
since a missing end is often one the assembly reads don't cover (#116). With no fill reads, there is
no retry.
"""

# The file completeGenome2.py lists the ends rebuilt from the fill reads in, one per line ("5'", "3'"),
# for the pipeline's logFile.log.
FROM_FILL = "endsFromFillReads.txt"

# What each attempt prints (to tools.log), as before #122: (joined, fused, not fused, no joined piece).
MESSAGES = {
    "5'": ("5' end successfully reconstructed!", "firstPortion successfully joined!", "firstPortion not joined",
           "5' end not reconstructed"),
    "3'": ("3' end successfully reconstructed!", "last portion successfully joined!", "last portion not joined",
           "3' end not reconstructed"),
}


def rebuild_end(end, genome, join, fuse, assembly_reads, fill_reads=None, say=print):
    """Rebuild the `end` ("5'" or "3'") of `genome`: (the new genome, "assembly" or "fill"), or
    (`genome` unchanged, None) if every attempt fails.

    `join(reads)` runs the joiner with a (read 1, read 2) pair and gives the joined piece, or None;
    `fuse(piece)` gives the genome with the piece fused on, or a sequence of 10 bases or fewer if it
    can't be. The assembly reads are tried first, then the fill reads, if any."""
    joined, fused, not_fused, not_joined = MESSAGES[end]
    attempts = [("assembly", assembly_reads)]
    if fill_reads is not None:
        attempts.append(("fill", fill_reads))
    for number, (which, reads) in enumerate(attempts):
        if number:
            say("Retrying the %s end with the %s reads" % (end, which))
        piece = join(reads)
        if piece is None:
            say(not_joined)
            continue
        say(joined)
        rebuilt = fuse(piece)
        if len(rebuilt) > 10:
            say(fused)
            return rebuilt, which
        say(not_fused)
    return genome, None
