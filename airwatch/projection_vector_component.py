"""Fixed-design Gaussian calculations for the component and ellipse comparison."""
from math import erf, isfinite, log, sqrt
from statistics import NormalDist

from .projection_vector_support import classify


FITS = ('ordinary', 'generalized')
REGIONS = ('ellipse', 'component')
MULTIPLIER = {'ellipse': sqrt(-2*log(.05)), 'component': NormalDist().inv_cdf(.975)}
ROUNDING = .0005  # Minimum and median are released to the nearest millimeter.


def band(error, sd, region):
    if not isfinite(sd) or sd <= 0 or region not in MULTIPLIER:
        raise ValueError('invalid component model')
    width = sd*MULTIPLIER[region]
    return classify(error, width), width


def probability(sd, region):
    """Fixed design and a centered Gaussian error, before any selection."""
    if not isfinite(sd) or sd <= 0 or region not in MULTIPLIER:
        raise ValueError('invalid component model')
    return erf(max(0., 25/sd-MULTIPLIER[region])/sqrt(2))


def peak_range(low, region):
    """Bounds due to rounding of a reported minimum half width alone."""
    if not isfinite(low) or low <= ROUNDING or region not in MULTIPLIER:
        raise ValueError('invalid minimum half width')
    return tuple(probability((low+offset)/MULTIPLIER[region], region)
                 for offset in (ROUNDING, -ROUNDING))
