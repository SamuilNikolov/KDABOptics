"""Online comparison of bounded primary time with a sparse second position timestamp."""
from dataclasses import dataclass

import numpy as np

from .distinct_reports import confirm
from .rolling_evidence import WINDOW
from .transition_clock import MISSING, UNCERTAIN

CAPS_MS = (0, 100, 250, 500, 850, 1000)


@dataclass(frozen=True)
class Age:
    low: np.ndarray
    high: np.ndarray
    conflict: np.ndarray
    reset: np.ndarray


def limits(primary, tag, received, cap_ms, policy):
    """Bounds on source age including the camera's ±20 ms exposure error.

    A cap is an external assumption on the age hidden by the primary clock.
    Release revokes that assumption from the first contradictory received tag.
    """
    if (primary.ndim != 2 or primary.shape != received.shape or tag.shape != primary.shape
            or received.dtype != np.bool_ or not np.isfinite(primary).all() or np.isinf(tag).any()
            or cap_ms not in CAPS_MS or policy not in ('range','open','strict','release')
            or policy == 'open' and cap_ms != 1000):
        raise ValueError('bad clock arrays or mode')
    lo, hi = primary-.05, primary+cap_ms/1000.+.05
    tagged = received & np.isfinite(tag)
    reset = np.zeros_like(received)
    conflict = np.zeros_like(received)
    if policy != 'range':
        fallback_lo = np.where(tagged, tag-.05, primary-.05)
        fallback_hi = np.where(tagged, tag+.05, primary+1.05)
        if policy == 'open':
            lo, hi = fallback_lo, fallback_hi
        else:
            lo = np.maximum(lo, fallback_lo)
            hi = np.minimum(hi, fallback_hi)
            # Intersect position times before expanding by the shared camera error.
            conflict = tagged & (hi < lo - 1.e-12)
            hi = np.maximum(hi,lo)
            if policy == 'strict':
                lo = np.where(conflict,np.nan,lo)
                hi = np.where(conflict,np.nan,hi)
            else:
                revoked = np.logical_or.accumulate(conflict,axis=1)
                reset = revoked & ~np.column_stack((np.zeros(len(primary),bool),revoked[:,:-1]))
                lo = np.where(revoked,fallback_lo,lo)
                hi = np.where(revoked,fallback_hi,hi)
    return Age(np.where(received,lo-.02,np.nan), np.where(received,hi+.02,np.nan), conflict, reset)


def residual(report, station, frame, speed, available, age):
    if any(z.shape != available.shape for z in (report,station,frame,speed,age.low,age.high)):
        raise ValueError('different packet grids')
    if available.dtype != np.bool_ or np.any(available & (~np.isfinite(report+station+frame+speed)
                                                         | (speed < 8.))):
        raise ValueError('bad optical record')
    r = report - station + frame*speed
    x = np.stack((r+age.low*speed, r+age.high*speed),axis=-1)
    x[~available] = np.nan
    return x


def decide(votes,reset):
    """No two-of-three confirmation may use a vote from before a revocation."""
    if (reset.ndim != 2 or reset.dtype != np.bool_
            or reset.shape != (len(votes),votes.shape[1]+WINDOW-1)):
        raise ValueError('invalid reset history')
    out = confirm(votes,2,3)[0]
    change = reset[:,WINDOW-1:]
    cannot = change.copy()
    cannot[:,1:] |= change[:,:-1] & (votes[:,1:] != votes[:,:-1])
    out[cannot & (out != MISSING)] = UNCERTAIN
    return out
