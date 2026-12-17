"""The genome's first and last bases, checked after gap filling (#384).

GapFiller (v1.11) mishandles a gap within a few hundred bases of the genome's start. Measured with the real
GapFiller on Merlin and three slices of the test reads (tests/harness/gapfiller_near_start.py), a 15-N gap
5 to 400 bases from the start never changed the bases before it, but 45 to 295 bases after it were lost; at
600 it was right. (Near the end the gap was mostly just left open.) In 17 runs on real samples no gap came
closer than 5,154 bases, but nothing stops one. So after each genome run gap_fill checks that every stretch
between gaps in the genome's first and last WINDOW bases is still in GapFiller's output, in order, the
first at the very start and the last at the very end; if not, it keeps the genome as given.

The TRIMMED bases next to each gap are left out: GapFiller cuts and rebuilds them by design. That is also
the check's blind spot: a gap 300 bases in lost just those 10 bases. An end that is N needn't stay put, as
GapFiller drops leading and trailing N.
"""

import re

WINDOW = 1000
TRIMMED = 10    # GapFiller's -t default: bases cut from each side of a gap

_STRETCH = re.compile(r"[^N]+")


def _missing(given, filled):
    """The first stretch of `given`'s first WINDOW bases not in `filled` in order, as 0-based (start, end), or
    None. The first stretch must start `filled` unless `given` starts with N."""
    window, at = given[:WINDOW], 0
    for m in _STRETCH.finditer(window):
        start = m.start() + (TRIMMED if m.start() > 0 else 0)
        end = m.end() - (TRIMMED if given[m.end():m.end() + 1] == "N" else 0)
        if end <= start:
            continue
        found = filled.find(given[start:end], at)
        if found < 0 or (start == 0 and found != 0):
            return start, end
        at = found + end - start
    return None


def ends_changed(given, filled):
    """None if `filled` (GapFiller's output) keeps the first and last WINDOW bases of `given` (the genome it was
    given), as above; otherwise ("start" or "end", the first and last base of the stretch that isn't kept,
    1-based in `given`, the nearest gap's distance from that end or None without a gap)."""
    given, filled = given.upper(), filled.upper()
    gaps = [(m.start(), m.end()) for m in re.finditer("N+", given)]
    lost = _missing(given, filled)
    if lost:
        return ("start", lost[0] + 1, lost[1], gaps[0][0] if gaps else None)
    lost = _missing(given[::-1], filled[::-1])
    if lost:
        return ("end", len(given) - lost[1] + 1, len(given) - lost[0], len(given) - gaps[-1][1] if gaps else None)
    return None


def log_line(change):
    """logFile.log's line for a change found by ends_changed."""
    end, first, last, gap = change
    why = (" (a gap %d bases from the %s; GapFiller mishandles gaps this close)" % (gap, end)
           if gap is not None else "")
    return ("GapFiller's output rejected: bases %d-%d of the genome it was given aren't in it%s. The genome "
            "before gap filling is kept.\n" % (first, last, why))
