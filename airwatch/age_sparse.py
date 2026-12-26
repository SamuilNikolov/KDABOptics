"""Fit both age hypotheses from the frozen tangent summaries without image replay."""
import numpy as np

from .age_exposures import fit
from .age_profile import inputs


def recover(views,v):
    """Restore the unoriented line of sight, which is sufficient for I - bbᵀ."""
    keep = [i for i,x in enumerate(views) if x is not None]
    if len(keep)<4:
        return None
    axis = v[keep]
    axis = axis/np.linalg.norm(axis,axis=1)[:,None]
    stamp,q,strength = (np.asarray(x,float) for x in zip(*(views[i] for i in keep),strict=True))
    # Original q is normalized projection of the velocity direction
    # into the transverse plane. The remainder is parallel to the ray.
    remainder = axis-strength[:,None]*q
    length = np.linalg.norm(remainder,axis=1)
    if (not np.isfinite(length).all() or (length<1.e-4).any()
            or (np.diff(stamp)<=0.).any() or np.any((strength<0.)|(strength>1.+1.e-6))
            or np.max(np.abs((q*axis).sum(axis=1)-strength))>1.e-6):
        return None
    return stamp,remainder/length[:,None]


def diagnose(first,update,audit):
    """Keep continuous margins. A fit does not verify the cause of a change."""
    n = update['n']
    if sum(x is not None for x in audit['views'][:n])<4:
        return dict(status='insufficient_bearings')
    t,k,v,_,anchor,_,_,lag = inputs(first,update,audit)
    rays = recover(audit['views'][:n],v)
    if rays is None:
        return dict(status='ambiguous_bearings')
    epoch = audit['fixes'][k-1][0]
    knots = np.arange(-10.,12.,2.)
    knots = knots[(knots>t.min()+.5)&(knots<t.max()-.5)]
    linear = fit(t,k,v,anchor,lag,epoch,np.array([]),rays)
    flexible = fit(t,k,v,anchor,lag,epoch,knots,rays)
    if not np.isfinite([linear,flexible]).all():
        raise ValueError('non-finite timing diagnostic')
    return dict(status='scored',bearings=len(rays[0]),candidate_lag_change_s=lag,
                constant_margin=linear,flexible_margin=flexible)
