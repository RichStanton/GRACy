"""N blocks close together, merged before gap filling (#383).

GapFiller (v1.11) runs on stage 3's scaffold across the central repeats, on stage 3's genome and on stage 6's.
It cuts 10 bases from each side of every N block, taking them as likely misassembled, and two blocks close
together break its sums. Measured on Merlin: blocks up to 20 bases apart lost the bases between them; at 8-fold,
21 to 31 apart repeated up to 10 bases, and 32 or more were handled correctly, but at 4-fold 35 apart lost
43 bases. The damage also threw off gaps further along. One block was closed at least as often as two. So
blocks fewer than MIN_APART bases apart are merged into one of the same total length before GapFiller runs.
"""

import re

MIN_APART = 50   # 35 apart failed at 4-fold; from 50 apart, at 2- to 16-fold, only as a single block also would

_BLOCK = re.compile(r"[Nn]+")


def merge_close(seq):
    """`seq` with every two N blocks fewer than MIN_APART bases apart merged into one (the bases between
    become N), and the merges made: (start, end, next start, next end, bases between) of each pair, as
    1-based positions in `seq`. The length never changes."""
    blocks = [(m.start(), m.end()) for m in _BLOCK.finditer(seq)]
    merges = [(a[0] + 1, a[1], b[0] + 1, b[1], b[0] - a[1])
              for a, b in zip(blocks, blocks[1:]) if b[0] - a[1] < MIN_APART]
    if not merges:
        return seq, []
    out = list(seq)
    for start, _, _, end, _ in merges:
        out[start - 1:end] = "N" * (end - start + 1)
    return "".join(out), merges


LOG_START = "N blocks at "


def log_line(merge, where=""):
    """logFile.log's line for one merge made by merge_close; `where` names the sequence if it isn't the
    genome."""
    place = " of " + where if where else ""
    return (LOG_START + "%d-%d and %d-%d" % merge[:4] + place + ", %d bases apart, joined into one before gap "
            "filling (GapFiller mishandles blocks this close)\n" % merge[4])


def merge_file(path, SeqIO):
    """Merge close N blocks in every record of the FASTA file `path`, rewritten in place; the merges made.
    `SeqIO` is Biopython's, passed in so this module imports without it."""
    records = [(record.id, merge_close(str(record.seq))) for record in SeqIO.parse(path, "fasta")]
    with open(path, "w") as out:
        for name, (seq, _) in records:
            out.write(">" + name + "\n" + seq + "\n")
    return [merge for _, (_, merges) in records for merge in merges]
