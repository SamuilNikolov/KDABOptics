"""Use an already completed optical trajectory to bracket an uncertain position time."""
from dataclasses import dataclass

import numpy as np

REASONS=('used','lost','no_recent_frame','no_fit','slow','outside','not_ready','gap','path_slow')


@dataclass(frozen=True)
class Estimate:
    status: np.ndarray
    state: np.ndarray
    bounds: np.ndarray
    first: np.ndarray
    last: np.ndarray


def lookup(recorded,received,position_age,half_width,finish,states,axis):
    """Piecewise-linear interpolation. Never bridge an invalid or uncompleted knot.

    Camera timestamps are the recorded times including camera clock error.
    The caller passes the source clock reading and its combined uncertainty.
    Use the full interval, including extrema at interior query epochs.
    """
    t=np.asarray(recorded,float)
    end=np.asarray(finish,float)
    x=np.asarray(states,float)
    axis=np.asarray(axis,float)
    r,a,w=np.broadcast_arrays(np.asarray(received,float),np.asarray(position_age,float),
                              np.asarray(half_width,float))
    if (t.ndim!=1 or len(t)<2 or r.ndim!=1 or not np.isfinite([r,a,w]).all() or
        np.any(w<=0.) or end.shape!=t.shape or x.shape!=(len(t),2,3) or
        np.any(np.diff(t)<=0.) or not np.isfinite(t).all() or np.isinf(end).any()
        or np.isinf(x).any() or axis.shape!=(3,) or not np.isclose(axis@axis,1.)):
        raise ValueError('invalid epoch or trajectory')
    lower=r-a-w
    upper=r-a+w
    first=np.searchsorted(t,lower,side='right')-1
    last=np.searchsorted(t,upper,side='left')
    outside=(first<0)|(last>=len(t))
    left=first.clip(0,len(t)-1)
    right=last.clip(0,len(t)-1)
    status=np.where(outside,'outside','used').astype('<U16')
    def reject(bad,reason):
        status[(status=='used')&bad]=reason
    def between(bad):
        cs=np.r_[0,np.cumsum(bad)]
        return cs[right+1]>cs[left]
    reject((t[right]>r+1.e-9)|between(~np.isfinite(end)),'not_ready')
    # Completion order follows the single ordered stereo grouping worker.
    if np.any(np.diff(end[np.isfinite(end)])<0.):
        raise ValueError('completion order reversed')
    reject(end[right]>r+.050000001,'not_ready')
    reject(between(~np.isfinite(x).all((1,2))),'gap')
    reject(between(x[:,1]@axis<8.),'path_slow')
    def at(query):
        j=np.searchsorted(t,query,side='right').clip(1,len(t)-1)
        f=(query-t[j-1])/(t[j]-t[j-1])
        return x[j-1]+f[:,None,None]*(x[j]-x[j-1])
    # At exact knots use their state even if a neighboring sample is absent.
    def interpolate(query):
        index=np.searchsorted(t,query,side='left').clip(0,len(t)-1)
        return np.where((t[index]==query)[:,None,None],x[index],at(query))
    mid=interpolate(r-a)
    lo=interpolate(lower)[:,0]@axis
    hi=interpolate(upper)[:,0]@axis
    low=np.minimum(lo,hi)
    high=np.maximum(lo,hi)
    station=x[:,0]@axis
    for step in range(1,int(np.max(right-left,initial=0))):
        valid=left+step<right
        pos=station[left[valid]+step]
        low[valid]=np.minimum(low[valid],pos)
        high[valid]=np.maximum(high[valid],pos)
    bounds=np.column_stack((low,high))
    reject(~np.isfinite(bounds).all(1)|~np.isfinite(mid).all((1,2)),'gap')
    invalid=status!='used'
    mid[invalid]=np.nan
    bounds[invalid]=np.nan
    return Estimate(status,mid,bounds,np.where(outside,-1,left),np.where(outside,-1,right))


def project(recorded,received,age,width,tick,states,axis,status):
    """Linear projection from the most recent eligible completed camera query."""
    valid=status=='used'
    if np.any(valid&((tick<0)|(tick>=len(states)))):
        raise ValueError('used report without a camera observation')
    indices=np.where(valid,tick,0)
    dt=recorded[indices]-received+age
    mid=states[indices].copy()
    mid[:,0]-=dt[:,None]*mid[:,1]
    level=mid[:,0]@axis
    radius=width*(mid[:,1]@axis)
    bounds=np.column_stack((level-radius,level+radius))
    if not np.isfinite(mid[valid]).all() or np.any(radius[valid]<0.):
        raise ValueError('invalid projection')
    mid[~valid]=np.nan
    bounds[~valid]=np.nan
    return Estimate(status,mid,bounds,tick,tick)
