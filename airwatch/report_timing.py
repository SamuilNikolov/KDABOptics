"""Timing consistency of sparse reports along a straight leg.

The allowed speeds are a scenario, not properties inferred from the reports.
Station and time are SI. Bounds concern timestamp corrections only if the
positions and motion envelope are exact. No timestamp is changed.
"""
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class Timing:
    min_radius_s: float
    feasible: np.ndarray
    extra_station_m: np.ndarray
    mean_speed_mps: np.ndarray


def check(t,station,low,high,*,radius=0.):
    """Smallest common bound on absolute individual timestamp corrections.

    Each interval needs travel time in [distance/high,distance/low].
    Every subchain has only two free endpoints, so a shortfall or excess
    can be at most 2*radius. Propagating both ways gives the marginal
    intervals for all endpoints under the supplied bound.
    """
    t,x=np.asarray(t,float),np.asarray(station,float)
    if (t.ndim!=1 or t.shape!=x.shape or len(t)<2 or
            not np.isfinite(t).all() or not np.isfinite(x).all() or
            not np.isfinite(radius) or radius<0. or
            np.any(np.diff(t)<=0.) or np.any(np.diff(x)<=0.)):
        raise ValueError('need an ordered, strictly forward leg')
    dt,ds=np.diff(t),np.diff(x)
    a,b=[np.broadcast_to(np.asarray(z,float),dt.shape) for z in (low,high)]
    if not (np.isfinite(a).all() and np.isfinite(b).all() and np.all((0.<a)&(a<=b))):
        raise ValueError('invalid speed range')
    lo,hi=ds/b,ds/a
    minimum=0.
    for err in (lo-dt,dt-hi):
        total=np.r_[0.,np.cumsum(err)]
        minimum=max(minimum,float(np.max(total-np.minimum.accumulate(total)))/2.)
    lower,upper=t-radius,t+radius
    for j in range(len(dt)):
        lower[j+1]=max(lower[j+1],lower[j]+lo[j])
        upper[j+1]=min(upper[j+1],upper[j]+hi[j])
    for j in reversed(range(len(dt))):
        lower[j]=max(lower[j],lower[j+1]-hi[j])
        upper[j]=min(upper[j],upper[j+1]-lo[j])
    intervals=np.column_stack((lower,upper))
    if radius<minimum:
        intervals[:]=np.nan
    return Timing(minimum,intervals,ds-np.clip(ds,a*dt,b*dt),ds/dt)


def interior_time(t,x,low,high):
    """Conditional middle time interval if the two outer stamps are exact."""
    if len(t)!=3:
        raise ValueError('requires exactly three reports')
    check(t,x,low,high)
    d=np.diff(np.asarray(x,float))
    lo,hi=d/np.asarray(high,float),d/np.asarray(low,float)
    a,b=max(t[0]+lo[0],t[2]-hi[1]),min(t[0]+hi[0],t[2]-lo[1])
    return (float(a),float(b)) if a<=b else None
