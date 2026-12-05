"""Percentages for the reads-filtering summary table (#75). Python 3.7, no deps."""

import math
from fractions import Fraction


def format_percent(part, whole):
    """100 * part / whole with two decimals, rounded half up; never scientific notation.

    Computed exactly on the counts (ints, or floats holding whole numbers), so a value such as
    19999/20000 = 99.995 rounds to "100.00" rather than suffering float error. whole == 0 raises
    ZeroDivisionError."""
    hundredths = math.floor(Fraction(part) * 10000 / Fraction(whole) + Fraction(1, 2))
    return "%d.%02d" % divmod(hundredths, 100)
