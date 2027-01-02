"""Fit one horizontal discrepancy on a frozen prefix. No original coordinates enter the fit."""
from fractions import Fraction

from .rooftop_manifest import require
from .rooftop_projection import cross, dot


FIXED = ('fixed_positive', 'fixed_nonpositive')
VARYING = ('varying_all_positive', 'varying_none_positive', 'varying_mixed')
UNAVAILABLE = ('vertical', 'rank_deficient')


def horizontal_normal(view, anchor):
    """Unnormalized bearing normal. Invert the supplied axes even if slightly rounded."""
    a, b, c = view.axes
    image = (anchor[0]-view.principal[0], anchor[1]-view.principal[1], view.focal)
    # Columns of the adjugate. The common determinant cancels in the projector.
    columns = cross(b, c), cross(c, a), cross(a, b)
    east, north = (dot(image, (col[j] for col in columns)) for j in (0, 1))
    return north, -east


def rank_two(determinant, count):
    """The trace of a sum of count unit-normal projectors is count."""
    require(2 <= count <= 12 and 0 <= 4*determinant <= count**2)
    q = Fraction(count, 2**52)**2
    return determinant*(1+q)**2 > q*count**2


def estimate(view, observations):
    """Return a failure reason or a fitted EN vector. Inputs use exact parsed fractions."""
    require(2 <= len(observations) <= 12)
    a = b = c = g = h = Fraction()
    for anchor, report in observations:
        require(len(anchor) == len(report) == 2 and view.inside(anchor))
        require(all(isinstance(x, (int, Fraction)) and type(x) is not bool for x in (*anchor, *report)))
        x, y = horizontal_normal(view, anchor)
        norm2 = x*x+y*y
        if not norm2:
            return 'vertical', None
        z = x*(report[0]-view.center[0])+y*(report[1]-view.center[1])
        a += x*x/norm2
        b += x*y/norm2
        c += y*y/norm2
        g += x*z/norm2
        h += y*z/norm2
    det = a*c-b*b
    require(a+c == len(observations))
    if not rank_two(det, len(observations)):
        return 'rank_deficient', None
    return None, ((c*g-b*h)/det, (a*h-b*g)/det)


def outcome(fit, shifts):
    """Only the scorer sees the shifts. Evaluate all applied directions for a varying course."""
    reason, value = fit
    require(2 <= len(shifts) <= 12 and all(len(s) == 2 and dot(s, s) > 0 for s in shifts))
    if reason is not None:
        require(reason in UNAVAILABLE and value is None)
        return reason
    require(value is not None)
    positive = sum(dot(value, s) > 0 for s in shifts)
    if all(s == shifts[0] for s in shifts):
        return FIXED[0] if positive else FIXED[1]
    return VARYING[0] if positive == len(shifts) else VARYING[1] if positive == 0 else VARYING[2]
