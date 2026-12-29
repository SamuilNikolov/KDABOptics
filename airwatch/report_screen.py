"""Screen individual reports before deciding on a horizontal discrepancy."""
import numpy as np

from .fit_consistency import RULES
from .pixel_clock import GRID, RECEIPTS, samples

# Positive flags are reasons to withhold a comparison, not evidence of no discrepancy.
FEATURES = ('scatter', 'recent', 'forecast')
BITS = dict(scatter=1, recent=2, forecast=4, height=8, speed=16)
POLICIES = dict(original=0, **BITS, both_optical=3, both_reported=24)
FIT_M = 5.
HEIGHT_M = 10.
SPEED_MPS = 3.


def reasons(age, keep, delta, valid):
    """Use only fit flags, times, availability and vertical / speed differences."""
    if (age.ndim != 2 or age.shape[1] != len(RECEIPTS) or valid.shape != age.shape
            or valid.dtype.kind != 'b' or keep.dtype.kind not in 'iu' or keep.shape != GRID.shape
            or delta.shape != (*age.shape, 2) or not np.isfinite(delta[valid]).all()):
        raise ValueError('incompatible report and image measurements')
    ok, i, j, _ = samples(RECEIPTS-age)
    mask = keep[i] & keep[j]
    if np.any(valid & (~ok | ((mask & 1) == 0))):
        raise ValueError('missing optical endpoint on available report')
    flags = np.zeros(age.shape, 'u1')
    for feature in FEATURES:
        accepted = 1 << RULES.index((feature, FIT_M))
        flags[(mask & accepted) == 0] |= BITS[feature]
    flags[np.abs(delta[..., 0]) > HEIGHT_M] |= BITS['height']
    flags[np.abs(delta[..., 1]) > SPEED_MPS] |= BITS['speed']
    flags[~valid] = 0
    return flags


def transitions(before, after):
    """Distinguish changed decisions on retained windows from lost observations."""
    use = after['available']
    if np.any(use & ~before['available']):
        raise ValueError('filter created an observation')
    out = dict(scheduled=len(use), available=int(use.sum()),
               lost=int((before['available'] & ~use).sum()))
    for k, now in after.items():
        if k == 'available':
            continue
        old = before[k]
        for suffix, mask in [('', now), ('_dropped', old & ~use),
                             ('_off', old & use & ~now), ('_on', now & ~old)]:
            out[k+suffix] = int(mask.sum())
    return out
