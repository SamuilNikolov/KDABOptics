"""Per-window bounds for a single image error shared by two residuals."""
from fractions import Fraction
from math import isfinite, lcm
from typing import NamedTuple


CUT = 5
RADII = tuple(Fraction(i, 4) for i in (0, 1, 2, 4, 6, 8, 10, 12))


class Window(NamedTuple):
    control: bool
    control_always: bool
    control_possible: bool
    new: bool
    new_always: bool
    new_possible: bool
    separate_possible: bool


def require(ok):
    if not ok:
        raise ValueError('inconsistent image-error bounds')


def sign(a, b, d):
    """Sign of a + b sqrt(d) using integers. Square only terms of opposite sign."""
    require(d >= 0)
    if d == 0 or b == 0:
        return (a > 0) - (a < 0)
    if a == 0 or (a > 0) == (b > 0):
        return 1 if b > 0 else -1
    diff = a*a-b*b*d
    return ((diff > 0) - (diff < 0)) * (1 if a > 0 else -1)


def integers(*values):
    """Scale the parsed coordinates and both radii by the same positive factor."""
    require(all(type(v) in (float, int, Fraction) and isfinite(v) for v in values))
    ratios = [v.as_integer_ratio() for v in values]
    scale = lcm(*(den for _, den in ratios))
    return tuple(num*(scale//den) for num, den in ratios)


def feasible(x1, x2, y1, y2, r, t, xx, yy):
    """Called only when the two inequalities can each be satisfied separately."""
    d1, d2 = y1-x1, y2-x2
    dd = d1*d1+d2*d2
    if dd == 0:
        return False

    # Farthest shifted residual in the error disk, u = r y / |y|.
    # The control must be strictly quiet at that same point.
    xy = x1*y1+x2*y2
    if sign(2*r*xy, xx+r*r-t*t, yy) < 0:
        return True

    # The remaining maximum is on |z| = t, with z = x + u.
    # Among feasible points maximize z.d, allowing equality on the two
    # circle boundaries here. Strict excess is needed to move off |z| = t.
    h = t*t+xx-r*r
    disc = 4*t*t*xx-h*h
    require(xx > 0 and disc >= 0)
    xd = x1*d1+x2*d2
    if sign(2*t*xd, -h, dd) >= 0:
        return True  # z = t d / |d| lies on the permitted arc.
    cross = abs(x1*d2-x2*d1)
    return sign(xx*dd+h*xd, cross, disc) > 0


def window(control, shifted, radius, threshold=CUT):
    """Warn at equality. New requires the same perturbation in both conditions."""
    require(len(control) == len(shifted) == 2)
    x1, x2, y1, y2, r, t = integers(*control, *shifted, radius, threshold)
    require(0 <= r < t)
    xx, yy = x1*x1+x2*x2, y1*y1+y2*y2
    low, high = (t-r)**2, (t+r)**2
    original = xx < t*t <= yy
    always = xx < low and yy >= high
    separate = xx < high and yy >= low
    possible = original or (separate and feasible(x1, x2, y1, y2, r, t, xx, yy))
    require(always <= original <= possible <= separate)
    return Window(xx >= t*t, xx >= high, xx >= low, original, always, possible, separate)
