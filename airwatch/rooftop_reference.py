"""Evaluate a frozen transverse estimate against independent report-epoch reference bounds."""
from .rooftop_distance import Measurement, exact
from .rooftop_manifest import require


LIMIT_M = 5
STATES = ('within', 'outside', 'boundary_with_radius', 'boundary_without_radius', 'missing_reference')


def resolve(interval):
    """The tolerance is closed. An interval touching it from outside remains unresolved."""
    lo, hi = interval
    require(exact(lo) and exact(hi) and lo <= hi)
    if -LIMIT_M <= lo and hi <= LIMIT_M:
        return 'within'
    if hi < -LIMIT_M or LIMIT_M < lo:
        return 'outside'
    return None


def assess(measurement, references):
    """Use one independent horizontal position and simultaneous radius per original pair.

    Pass None for a missing reference. Never drop a pair in order to score the rest.
    Reported positions and imposed changes have no role in this error calculation.
    """
    require(isinstance(measurement, Measurement))
    n = len(measurement.normals)
    require(2 <= n <= 12 and len(references) == n)
    positions, radii = [], []
    for item in references:
        if item is None:
            continue
        point, radius = item
        require(len(point) == 2 and all(exact(x) for x in point))
        require(exact(radius) and radius >= 0)
        positions.append(point)
        radii.append(radius)
    if len(positions) != n:
        return 'missing_reference'
    result = resolve(measurement.reference_error(positions, radii))
    if result is not None:
        return result
    return 'boundary_with_radius' if any(radii) else 'boundary_without_radius'


def bounds(counts, *, entries, warnings, measurements):
    """Count limits on this sample, conditional on simultaneous bounds and frozen axes."""
    require(set(counts) <= set(STATES))
    values = {k: counts.get(k, 0) for k in STATES}
    require(all(type(x) is int and x >= 0 for x in (entries, warnings, measurements, *values.values())))
    require(entries >= warnings >= measurements == sum(values.values()))
    qualified = measurements-values['missing_reference']
    lower = values['within']
    upper = measurements-values['outside']

    def limits(n, top):
        require(0 <= lower <= top <= n)
        return dict(lower_count=lower, upper_count=top, denominator=n) if n else None

    return dict(counts=values, missing_estimate=warnings-measurements,
                per_entry=limits(entries, upper), per_warning=limits(warnings, upper),
                per_estimate=limits(measurements, upper),
                per_complete_reference=limits(qualified, qualified-values['outside']))
