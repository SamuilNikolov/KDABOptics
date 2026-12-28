"""Minimum station tolerance for independently uncertain report times."""
from dataclasses import dataclass

import numpy as np
from scipy.optimize import linprog


@dataclass(frozen=True)
class Frontier:
    station_radius_m: float
    time_changes_s: np.ndarray
    station_changes_m: np.ndarray


def frontier(seconds,station,low,high,time_radius):
    """Return one minimax witness under per-segment average speed bounds.

    Timestamps and stations use seconds and metres. Each has its own signed
    error. The time radius is supplied, while the largest allowed station
    correction is minimized. Order is preserved, allowing coincident samples.
    The witness demonstrates feasibility only and should not repair a feed.
    """
    t,x=np.asarray(seconds,float),np.asarray(station,float)
    if (t.ndim!=1 or len(t)<2 or t.shape!=x.shape or
            not np.isfinite(t).all() or not np.isfinite(x).all() or
            np.any(np.diff(t)<=0.) or np.ndim(time_radius)!=0 or
            not np.isfinite(time_radius) or time_radius<0.):
        raise ValueError('invalid timeline or radius')
    n=len(t)
    dt,dx=np.diff(t),np.diff(x)
    lo,hi=[np.broadcast_to(np.asarray(z,float),dt.shape) for z in (low,high)]
    if not (np.isfinite(lo).all() and np.isfinite(hi).all() and np.all((lo>0.)&(lo<=hi))):
        raise ValueError('invalid speed envelope')

    # Variables [time corrections, station corrections, station radius].
    identity=np.eye(2*n+1)
    a,b=identity[:n],identity[n:2*n]
    da,db=np.diff(a,axis=0),np.diff(b,axis=0)
    objective=identity[-1]
    lhs=np.vstack((-da,db-hi[:,None]*da,lo[:,None]*da-db,
                   b-objective,-b-objective))
    rhs=np.r_[dt,hi*dt-dx,dx-lo*dt,np.zeros(2*n)]
    bounds=[(-time_radius,time_radius)]*n+[(None,None)]*n+[(0.,None)]
    result=linprog(objective,A_ub=lhs,b_ub=rhs,bounds=bounds,method='highs')
    if not result.success or np.max(lhs@result.x-rhs)>1.e-5:
        raise RuntimeError('unable to verify a feasible witness')
    return Frontier(float(result.fun),result.x[:n],result.x[n:2*n])
