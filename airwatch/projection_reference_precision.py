"""Sensitivity of two fixed first-warning comparisons to a common reference radius."""
from fractions import Fraction
from math import isfinite


RADII_CM = (0, 50, 100, 150, 200, 250, 500)
BUDGETS = tuple(sorted(set(RADII_CM) | {2*r for r in RADII_CM}))
LIMIT_M = 5


def require(ok):
    if not ok:
        raise ValueError('inconsistent reference precision comparison')


def classify(measured, error, ratio, budget_cm):
    """Classify an error interval about the simulated result on a fixed set of pairs.

    Error = measured minus the actual report discrepancy. Ratio = length of the
    sum of unit bearings divided by the pair count. The effective budget equals
    one radius for centers on truth and twice the radius for all allowed centers.
    """
    require(all(type(v) in (int, float, Fraction) and isfinite(v) for v in (measured, error, ratio)))
    require(0 < ratio <= 1 and type(budget_cm) is int and budget_cm >= 0)
    scale = 100*ratio
    clearance = (LIMIT_M-abs(error))*scale
    if clearance >= budget_cm:
        tolerance = 'within'
    elif clearance < -budget_cm:
        tolerance = 'outside'
    else:
        tolerance = 'unresolved'

    # Compare both estimates against the SAME uncertain target. The errors
    # are e and e - measured. The squared error difference is linear in e.
    twice = (measured-2*error)*scale*(1 if measured >= 0 else -1)
    if measured == 0 or (budget_cm == 0 and twice == 0):
        winner = 'tie'
    elif twice > 2*budget_cm:
        winner = 'measured'
    elif twice < -2*budget_cm:
        winner = 'zero'
    else:
        winner = 'unresolved'
    return tolerance, winner
