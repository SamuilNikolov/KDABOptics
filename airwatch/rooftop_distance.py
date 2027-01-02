"""Signed transverse distance on a fixed set of verified report and image pairs."""
from dataclasses import dataclass
from fractions import Fraction as Q
from math import isqrt

from .rooftop_manifest import require
from .rooftop_projection import dot, horizontal_normal


BANDS = ('zero', 'boundary')+tuple(s+str(k) for s in ('negative_', 'positive_') for k in range(1, 5))
MISSING = ('vertical', 'unresolved_axis')


def exact(x):
    return type(x) in (int, Q)


def root(x):
    """Enclose a nonnegative rational square root. Preserve rational roots exactly."""
    require(exact(x) and x >= 0)
    a, b = x.numerator, x.denominator
    p, q = isqrt(a), isqrt(b)
    if p*p == a and q*q == b:
        return Q(p, q), Q(p, q)
    scale = 10**30
    k = isqrt((a*scale*scale)//b)
    return Q(k, scale), Q(k+1, scale)


def sum_units(normals, vectors):
    """Bound the sum of dot products with unit normals, normalizing each separately."""
    require(len(normals) == len(vectors))
    lo = hi = Q()
    for n, v in zip(normals, vectors, strict=True):
        require(len(v) == 2 and all(map(exact, v)))
        z = dot(n, v)
        a, b = root(Q(z*z, dot(n, n)))
        lo, hi = (lo+a, hi+b) if z >= 0 else (lo-b, hi-a)
    return lo, hi


def resultant(normals):
    """Length of the sum of the unit normals, also the length of the bearing sum."""
    low = high = Q()
    for axis in ((1, 0), (0, 1)):
        a, b = sum_units(normals, [axis]*len(normals))
        low += max(a, -b, 0)**2
        high += max(a*a, b*b)
    return root(low)[0], min(root(high)[1], Q(len(normals)))


@dataclass(frozen=True, repr=False)
class Measurement:
    center: tuple
    normals: tuple
    length: tuple
    distance: tuple

    def effect(self, offsets):
        """Apply the same linear functional to a known change, after measurement."""
        return component(self.normals, self.length, offsets)

    def reference_error(self, positions, radii):
        """Error in distance relative to independent report-epoch truth on these same rays.

        positions are horizontal reference locations in the original coordinate frame.
        Each radius must bound position and timing error together, in meters.
        """
        require(len(radii) == len(positions) == len(self.normals))
        require(all(exact(r) and r >= 0 for r in radii))
        return component(self.normals, self.length, relative(self.center, positions), sum(radii))


def relative(center, positions):
    require(len(center) == 2 and all(map(exact, center)))
    result = []
    for p in positions:
        require(len(p) == 2 and all(map(exact, p)))
        result.append((p[0]-center[0], p[1]-center[1]))
    return result


def component(normals, length, offsets, allowance=0):
    lo, hi = sum_units(normals, offsets)
    ratios = [v/d for v in (lo-allowance, hi+allowance) for d in length]
    return min(ratios), max(ratios)


def estimate(view, observations):
    """Use only the frozen camera, measured pixels and one stream of EN reports."""
    require(2 <= len(observations) <= 12)
    pixels, reports = zip(*observations, strict=True)
    offsets = relative(view.center[:2], reports)
    normals = []
    for pixel in pixels:
        require(len(pixel) == 2 and all(map(exact, pixel)) and view.inside(pixel))
        # The vector fit uses the opposite normal. Its projector is sign invariant.
        x, y = horizontal_normal(view, pixel)
        normals.append((-x, -y))
    if (0, 0) in normals:
        return 'vertical', None
    length = resultant(normals)
    if not length[0]:
        return 'unresolved_axis', None
    return None, Measurement(view.center[:2], tuple(normals), length, component(normals, length, offsets))


def signed_band(interval):
    """Use the simulation cut points. Never round a crossing to one side."""
    lo, hi = interval
    require(exact(lo) and exact(hi) and lo <= hi)

    def code(x):
        if not x:
            return 'zero'
        index = sum(abs(x) > limit for limit in (5, 10, 25))
        return ('positive_' if x > 0 else 'negative_')+str(1+index)

    return code(lo) if code(lo) == code(hi) else 'boundary'


def record(counts, arm, measured, shifts):
    """Keep only fixed categories. The measurement has already been made."""
    reason, result = measured
    require((arm == 'control') == (not shifts))
    if reason is not None:
        require(reason in MISSING and result is None)
        counts[arm, 'distance', reason] += 1
        return
    counts[arm, 'distance', signed_band(result.distance)] += 1
    if shifts:
        series = 'fixed' if len(set(shifts)) == 1 else 'varying'
        counts[arm, 'change', series, signed_band(result.effect(shifts))] += 1


def summarize(counts, arm):
    """Report one measurement or a reason for withholding it at each first warning."""
    measured = {k: counts[arm, 'distance', k] for k in BANDS}
    missing = {k: counts[arm, 'distance', k] for k in MISSING}
    available = sum(measured.values())
    require(available+sum(missing.values()) == counts[arm, 'warned'])
    result = dict(available=available, missing=missing, measured_m=measured)
    if arm != 'control':
        changes = {}
        for series in ('fixed', 'varying'):
            changes[series] = {k: counts[arm, 'change', series, k] for k in BANDS}
            require(sum(changes[series].values()) <= counts[arm, series])
        require(sum(sum(d.values()) for d in changes.values()) == available)
        require(missing['vertical'] == counts[arm, 'vertical'])
        result['imposed_change_m'] = changes
    return result
