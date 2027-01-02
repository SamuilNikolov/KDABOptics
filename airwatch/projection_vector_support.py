"""Paired projections of the report-error ellipses across the aircraft course."""
from math import isfinite
from typing import NamedTuple


class Result(NamedTuple):
    point: str
    right: str
    left: str
    wide: bool
    missed: bool


def require(ok):
    if not ok:
        raise ValueError('incompatible paired interval evidence')


def classify(error, width, shift=25):
    """Classify the two projections using only the unshifted component and half width.

    P / N denote wholly on the correct / wrong side. Z includes either zero
    endpoint. Point codes match the first-warning reversal comparison.
    """
    require(all(isfinite(x) for x in (error, width, shift)) and width >= 0 and shift > 0)

    def side(x):
        return 'P' if x > width else 'N' if x < -width else 'Z'

    labels = side(shift+error), side(shift-error)
    point = 'B' if abs(error) < shift else 'R' if error > 0 else 'L'
    return Result(point, *labels, width >= shift, abs(error) > width)
