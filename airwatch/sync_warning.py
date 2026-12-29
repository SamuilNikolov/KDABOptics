"""Causal tests for persistent vertical disagreement between calibrated sightlines."""
from dataclasses import dataclass

import numpy as np

from .turn_sync import align, unit

# Windows in camera slots, threshold in units of the nominal standard error.
RULES={'short3':(15,3.),'short4':(15,4.),'long3':(45,3.),'long4':(45,4.)}


@dataclass(frozen=True)
class Evidence:
    n: np.ndarray
    score: np.ndarray
    warning: np.ndarray


def residual(eyes,u,v,prior):
    """Signed angle to A's epipolar plane in radians, with B on the old calibration.

    B interpolation requires the same two-exposure buffer as triangulation.
    The plane is undefined when the viewing ray is parallel to the baseline.
    """
    eyes,u,v=map(lambda x:np.asarray(x,float),(eyes,u,v))
    if (eyes.shape!=(2,3) or not np.isfinite(eyes).all() or np.linalg.norm(eyes[1]-eyes[0])<1.
            or u.shape!=v.shape or u.ndim!=2 or u.shape[1]!=3):
        raise ValueError('expected two stations and paired bearings')
    for x in (u,v):
        good=np.isfinite(x).all(1)
        if (np.isinf(x).any() or np.any(good!=np.isfinite(x).any(1)) or
                np.any(np.abs(np.linalg.norm(x[good],axis=1)-1.)>1.e-6)):
            raise ValueError('invalid direction')
    normal=unit(np.cross(eyes[1]-eyes[0],u))
    corrected=align(v,prior.age_s,prior.heading_deg)
    return np.arcsin(np.clip(np.sum(normal*corrected,axis=1),-1.,1.))


def evidence(angle,ticks,sigma,method):
    """Raw signed mean against zero. Missing exposures do not add evidence."""
    angle=np.asarray(angle,float)
    ticks=np.asarray(ticks)
    if (angle.ndim!=1 or np.isinf(angle).any() or ticks.ndim!=1 or not len(ticks)
            or ticks.dtype.kind not in 'iu' or np.any(ticks[1:]<=ticks[:-1])
            or ticks[0]<0 or ticks[-1]>=len(angle) or not 0.<sigma<np.inf):
        raise ValueError('invalid observation grid')
    span,threshold=RULES[method]
    end=ticks.astype(np.int64)+1
    start=np.maximum(0,end-span)
    def totals(x):
        sums=np.r_[0,np.cumsum(x)]
        return sums[end]-sums[start]
    n=totals(np.isfinite(angle))
    score=totals(np.nan_to_num(angle))/(sigma*np.sqrt(np.maximum(n,1)))
    score=np.where(n*2>=span,score,np.nan)
    return Evidence(n,score,np.abs(score)>=threshold)


def hold(alarm,duration):
    """Hold only after the first alert, never retrospectively invalidate states."""
    if (alarm.ndim!=1 or alarm.dtype.kind!='b' or not isinstance(duration,int)
            or duration<=0 or not len(alarm)):
        raise ValueError('invalid alarm duration')
    at=np.arange(len(alarm))
    return at-np.maximum.accumulate(np.where(alarm,at,-duration))<duration
