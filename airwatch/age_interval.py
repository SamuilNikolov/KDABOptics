"""Sensitivity of a 1 Hz position comparison to uncertain *additional* report age.

The optical tracks and early clock fit are frozen. Ages bound the change in
latency since calibration. These intervals cover latency scenarios only.
They are neither statistical confidence intervals nor spoofing decisions.
"""
import numpy as np

from .strip_motion import compare


def interval(delta, speed, t, usable, lower, upper):
    """Return extremes of the late-window median after an early clock fit.

    Positive means the reported position is ahead. A stale report on a
    forward path needs a positive correction. Age arguments broadcast to
    the report array. Age bounds are in seconds, shift bounds in metres.
    """
    d,v,ts,valid,lo,hi=np.broadcast_arrays(
        np.asarray(delta,float),np.asarray(speed,float),np.asarray(t,float),
        np.asarray(usable,bool),np.asarray(lower,float),np.asarray(upper,float))
    if (d.ndim<1 or not np.isfinite(ts).all() or not np.isfinite(lo).all()
            or not np.isfinite(hi).all() or np.any(lo>hi)):
        raise ValueError('invalid timestamps or age bounds')
    def endpoint(age):
        corrected=d+np.where(ts>=9.3,v*age,0.)
        return compare(corrected,v,ts,valid)[1]
    return endpoint(lo),endpoint(hi)


def decisions(lo,hi,threshold=20.):
    """Separate no solution, unresolved, within band, ahead or behind."""
    lo,hi=np.broadcast_arrays(np.asarray(lo,float),np.asarray(hi,float))
    ok=np.isfinite(lo)&np.isfinite(hi)
    if not 0.<threshold<np.inf or np.any(lo[ok]>hi[ok]):
        raise ValueError('invalid interval or threshold')
    ahead=ok&(lo>=threshold)
    behind=ok&(hi<=-threshold)
    inside=ok&(lo>-threshold)&(hi<threshold)
    return dict(missing=~ok,unresolved=ok&~(ahead|behind|inside),
                inside=inside,ahead=ahead,behind=behind)


def bounds(mode,observed=None):
    """Metadata modes use a separate noisy measurement, never the exact age."""
    if mode=='point':
        return 0.,0.
    if mode=='unknown':
        return 0.,.8
    if mode=='either':
        return -.8,.8
    if mode not in ('ms050','ms200') or observed is None:
        raise ValueError('unknown mode or missing timing data')
    half=.05 if mode=='ms050' else .2
    obs=np.asarray(observed,float)
    if not np.isfinite(obs).all() or np.any((obs < -half)|(obs > .8+half)):
        raise ValueError('no overlap with assumed additional age')
    return np.maximum(0.,obs-half),np.minimum(.8,obs+half)
