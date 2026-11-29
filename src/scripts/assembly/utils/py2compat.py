"""Python 2 number formatting, for code ported from Python 2 that must print identical output.

Used by scaffold_builder.py (#17, ADR-0005 decision 5). Python 3 differs silently from Python 2 in
two ways that change printed numbers:

* round(x, n): Python 2 rounds halves AWAY FROM ZERO (round(0.125, 2) == 0.13); Python 3 rounds
  them to even (0.12). Both work on the exact binary value (round(2.675, 2) == 2.67 in both).
* str(float): Python 2 prints 12 significant digits and keeps a trailing ".0"
  (str(1.0/3) == '0.333333333333'); Python 3 prints the shortest repr.
"""

from decimal import Decimal, ROUND_HALF_UP


def py2_round(x, ndigits=0):
    """round() as Python 2.7 does it: exact binary value, halves away from zero, returns float."""
    quantum = Decimal(1).scaleb(-ndigits)            # 10 ** -ndigits, exactly
    return float(Decimal(x).quantize(quantum, rounding=ROUND_HALF_UP))   # HALF_UP = away from 0


def py2_str(x):
    """str() of a number as Python 2.7 prints it (floats: '%.12g', keeping '.0')."""
    if not isinstance(x, float):
        return str(x)
    s = "%.12g" % x
    if not any(c in s for c in ".enia"):              # no point, exponent, inf or nan
        s += ".0"
    return s


# --- Python 2.7 dict iteration order --------------------------------------------------------
# Python 2 iterated a dict in hash-table slot order; Python 3.6+ iterates in insertion order. Some
# of scaffold_builder's outputs (ambiguous / unplaced contigs) are written in dict order, so the
# port keeps Python 2's. This reproduces CPython 2.7 (64-bit, hash randomisation off, the default)
# for str keys: string hash, open addressing with perturbation, dummies left by deletion, and
# resizing. Checked against the real interpreter by tests/test_scaffold_builder_py3.py.

_MASK64 = (1 << 64) - 1
_PERTURB_SHIFT = 5
_MINSIZE = 8
_DUMMY = object()


def _py2_str_hash(s):
    """hash(s) for a Python 2.7 str, as a signed 64-bit value (string_hash in stringobject.c)."""
    data = s.encode("latin-1")
    if not data:
        return 0
    x = (data[0] << 7) & _MASK64
    for byte in data:
        x = ((1000003 * x) & _MASK64) ^ byte
    x ^= len(data)
    if x >= 1 << 63:
        x -= 1 << 64          # signed long
    return -2 if x == -1 else x


class Py2Dict(dict):
    """A dict (str keys) that iterates in the order Python 2.7's dict would have."""

    def __init__(self):
        super().__init__()
        self._slots = [None] * _MINSIZE      # None = never used; _DUMMY = deleted; else (hash, key)
        self._fill = 0                       # used + dummy slots

    def _lookup(self, key, h):
        """Slot index for key: its own slot, else the first free one (lookdict_string)."""
        mask = len(self._slots) - 1
        i = h & mask
        entry = self._slots[i]
        if entry is None or (entry is not _DUMMY and entry[1] == key):
            return i
        freeslot = i if entry is _DUMMY else None
        perturb = h & _MASK64                # size_t
        while True:
            i = ((i << 2) + i + perturb + 1) & _MASK64
            j = i & mask
            entry = self._slots[j]
            if entry is None:
                return j if freeslot is None else freeslot
            if entry is not _DUMMY and entry[1] == key:
                return j
            if entry is _DUMMY and freeslot is None:
                freeslot = j
            perturb >>= _PERTURB_SHIFT

    def _resize(self, minused):
        newsize = _MINSIZE
        while newsize <= minused:
            newsize <<= 1
        old = self._slots
        self._slots = [None] * newsize
        mask = newsize - 1
        used = 0
        for entry in old:                    # re-insert live entries in old slot order
            if entry is None or entry is _DUMMY:
                continue
            h = entry[0]
            i = h & mask
            perturb = h & _MASK64
            while self._slots[i & mask] is not None:
                i = ((i << 2) + i + perturb + 1) & _MASK64
                perturb >>= _PERTURB_SHIFT
            self._slots[i & mask] = entry
            used += 1
        self._fill = used

    def __setitem__(self, key, value):
        is_new = key not in self
        super().__setitem__(key, value)
        if not is_new:
            return                           # replacing a value doesn't move the key
        h = _py2_str_hash(key)
        i = self._lookup(key, h)
        if self._slots[i] is None:
            self._fill += 1
        self._slots[i] = (h, key)
        used = len(self)
        if self._fill * 3 >= len(self._slots) * 2:
            self._resize((2 if used > 50000 else 4) * used)

    def __delitem__(self, key):
        super().__delitem__(key)
        self._slots[self._lookup(key, _py2_str_hash(key))] = _DUMMY   # fill unchanged

    def __iter__(self):
        return iter([e[1] for e in self._slots if e is not None and e is not _DUMMY])

    def keys(self):
        return list(self)

    def items(self):
        return [(k, self[k]) for k in self]

    def values(self):
        return [self[k] for k in self]
