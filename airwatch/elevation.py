"""Height sensitivity to an unknown, time-varying horizontal displacement."""
import math

import numpy as np


def at_cap(result, cap_m):
    """Hold the weights fixed so that increasing the allowance can only weaken a sign."""
    if not 0 <= cap_m < math.inf:
        raise ValueError('invalid horizontal allowance')
    if result['status'] != 'estimated':
        return dict(status=result['status'], cap_m=cap_m, sign=0)
    h = result['estimate_m']
    margin = result['base_m'] + cap_m * result['sensitivity']
    return dict(status='estimated', cap_m=cap_m, low_m=h-margin, high_m=h+margin,
                estimate_m=h, sign=1 if h > margin else -1 if h < -margin else 0)


def estimate(times, rays, rates, points, *, sigma=3., rho=.9, random_deg=.02,
             fixed_deg=.015, bound=.25, multiplier=3., design_m=50.):
    """All positions are relative to the eye. Rates are derivatives of unit rays.

    Estimate the weighted mean discrepancy in up. The nuisance bound applies
    at every sample, without assuming constant horizontal displacement.
    """
    t, r, v, p = (np.asarray(x, float) for x in (times, rays, rates, points))
    if (t.ndim != 1 or any(x.shape != (len(t), 3) for x in (r, v, p))
            or not all(np.isfinite(x).all() for x in (t, r, v, p))
            or np.any(np.diff(t) <= 0)
            or not np.allclose(np.linalg.norm(r, axis=1), 1., atol=1.e-6, rtol=0)):
        raise ValueError('invalid observations')
    if (not all(map(math.isfinite, (sigma, rho, random_deg, fixed_deg, bound, multiplier, design_m)))
            or sigma <= 0 or not 0 <= rho < 1 or not 0 <= bound <= 1
            or min(random_deg, fixed_deg, design_m) < 0 or multiplier <= 0):
        raise ValueError('invalid elevation settings')
    if len(t) < 12 or t[-1]-t[0] < 3.:
        return dict(status='warmup')
    horizontal = np.hypot(r[:, 0], r[:, 1])
    depth = np.sum(r*p, axis=1)
    if np.any(horizontal < .05) or np.any(depth <= 0):
        return dict(status='outside_geometry')
    tangent = r[:, 2]/horizontal
    a = np.column_stack((-r[:, :2]*(tangent/horizontal)[:, None], np.ones(len(t))))
    # a @ ray = 0, a_z = 1. A horizontal displacement of length D
    # contributes at most D * |tan(elevation)| to the height residual.
    slope = np.abs(tangent)
    scale = depth/horizontal
    motion = np.sum(v*a, axis=1)*depth
    cov = sigma**2 * rho**(np.abs(t[:, None]-t[None, :])/.2) * (a@a.T)
    cov += math.radians(fixed_deg)**2 * np.outer(scale, scale)
    cov.flat[::len(t)+1] += (math.radians(random_deg)*scale)**2
    # Use a fixed design scale for every sensitivity curve. Clipping negative
    # weights is a heuristic, not an optimal constrained least-squares fit.
    penalty = (design_m**2*np.outer(slope, slope) + bound**2*np.outer(motion, motion))
    w = np.linalg.solve(cov + penalty/multiplier**2, np.ones(len(t)))
    w = np.maximum(w, 0.)
    w /= w.sum()
    h = float(w@np.sum(a*p, axis=1))
    sensitivity = float(w@slope)
    noise = multiplier*math.sqrt(float(w@cov@w))
    clock = bound*abs(float(w@motion))
    excess = max(0., abs(h)-noise-clock)
    # A perfectly horizontal optical track cannot couple any horizontal
    # error into height in this first-order model. Keep infinity out of JSON.
    critical = excess/sensitivity if sensitivity else (None if excess else 0.)
    return dict(status='estimated', estimate_m=h, noise_m=noise, clock_m=clock,
                base_m=noise+clock, sensitivity=sensitivity, critical_m=critical,
                mean_time_s=float(w@t), max_weight=float(w.max()))
