"""Shell-free replacement for `sort -kN rn,N rn [-kM rn,M rn ...]` (GNU coreutils), #49.

Used where the order decides a result (annotation picks a locus's best protein model from the top
tblastn hits), so it reproduces GNU sort exactly, ties included:
  - fields are blank-separated, numbered from 1; a missing field is empty;
  - `n` reads the field's leading number (blanks skipped, optional "-", digits, "." digits) and
    stops at anything else, so "1.5e+03" is 1.5 and an empty or non-numeric field is 0;
  - `r` on each key orders it descending;
  - lines equal on every key are ordered by the whole line, ascending, in the locale's collation
    (what `sort` uses: LC_ALL, else LC_COLLATE, else LANG; C if that locale isn't installed).
Python 3.7.
"""

import locale
import os
import re

_NUMBER = re.compile(r"[ \t]*(-?[0-9]*(?:\.[0-9]*)?)")


def numeric_prefix(text):
    """The value `sort -n` gives a field."""
    digits = _NUMBER.match(text).group(1)
    if digits in ("", "-", ".", "-.") or not re.search(r"[0-9]", digits):
        return 0.0
    return float(digits)


def _field(line, n):
    fields = line.split()
    return fields[n - 1] if len(fields) >= n else ""


def _environment_collation():
    for var in ("LC_ALL", "LC_COLLATE", "LANG"):
        if os.environ.get(var):
            return os.environ[var]
    return "C"


def sort_numeric_desc(lines, keys, collation_locale=None):
    """`lines` (without newlines) ordered as `sort -k K1rn,K1rn -k K2rn,K2rn ...` would order them.
    `collation_locale`: the locale ties are collated in; default: the environment's, as sort."""
    wanted = collation_locale or _environment_collation()
    previous = locale.setlocale(locale.LC_COLLATE)
    try:
        try:
            locale.setlocale(locale.LC_COLLATE, wanted)
        except locale.Error:
            locale.setlocale(locale.LC_COLLATE, "C")   # sort also falls back to C
        decorated = [(tuple(-numeric_prefix(_field(l, k)) for k in keys), locale.strxfrm(l), l) for l in lines]
    finally:
        locale.setlocale(locale.LC_COLLATE, previous)
    decorated.sort(key=lambda d: (d[0], d[1]))
    return [d[2] for d in decorated]


def sort_file_numeric_desc(src, dest, keys, head=None):
    """`sort <keys> src | head -<head> > dest` (head=None: all lines)."""
    with open(src) as fh:
        lines = fh.read().splitlines()
    ordered = sort_numeric_desc(lines, keys)
    if head is not None:
        ordered = ordered[:head]
    with open(dest, "w") as fh:
        fh.write("".join(l + "\n" for l in ordered))
