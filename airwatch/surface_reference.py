"""Check the runway reference against a second parallel feature before releasing heights."""
from dataclasses import dataclass

import cv2
import numpy as np

from .flare_replay import estimate
from .flare_ruler import detect,gauge


@dataclass(frozen=True)
class Observation:
    tire_offset: np.ndarray
    dark_offset: float | None


@dataclass(frozen=True)
class Result:
    status: str
    approach_checks: int
    ground_checks: int
    gap_change_m: float | None
    heights: dict
    fit: tuple | None


def trough(image,measurement):
    """Find one distinct dark band on the neutral side of the grass boundary.

    Follow the slope across the runway and take the median over columns to
    suppress localized wheels. This is an image landmark, not a tire track ID.
    """
    if image.dtype!=np.uint8 or image.ndim!=3 or image.shape[1:]!=(960,3):
        raise ValueError('need a 960 pixel wide BGR strip')
    cols=np.arange(24,936)
    edge=measurement.border(cols)
    if not np.isfinite(edge).all() or edge.min()<0:
        return None
    rows=np.rint(edge).astype(int)
    limit=min(80,len(image)-1-rows.max())
    if limit<30:
        return None
    lum=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
    pixels=lum[rows+np.arange(limit+1)[:,None],cols]
    profile=np.median(pixels,axis=1)
    smooth=np.convolve(profile,[.1,.2,.4,.2,.1],mode='same')
    idx=np.arange(13,limit-12)
    depth=np.minimum(smooth[idx-10],smooth[idx+10])-smooth[idx]
    plausible=(depth>=12.)&(smooth[idx]<smooth[idx+1])&(smooth[idx]<=smooth[idx-1])
    candidates=idx[plausible]
    if not len(candidates) or np.ptp(candidates)>6:
        return None
    k=candidates[np.argmin(smooth[candidates])]
    # Refine to the center of the local intensity deficit.
    around=np.arange(k-5,k+6)
    weights=np.maximum(0.,min(smooth[k-10],smooth[k+10])-smooth[around])
    return float(np.average(around,weights=weights))


def observe(image,aspect,track,threshold=43):
    m=detect(image,threshold)
    if m is None:
        return None
    tire=gauge(m,aspect,track)
    band=trough(image,m)
    if band is not None:
        scale=(m.tires[1,0]-m.tires[0,0])*np.hypot(1.,aspect)/(aspect*track)
        band/=scale
    return Observation(tire,band)


def confirm(observations,times,approach,rollout,*,tolerance=.075):
    """Retrospective, fail closed. Never return an unchecked point as a height."""
    ids=[*approach,*rollout]
    if (not 0.<tolerance<=.20 or len(approach)<1 or len(rollout)<1
            or np.any(np.diff(ids)<=0) or not np.isfinite([times[i] for i in ids]).all()
            or np.any(np.diff([times[i] for i in ids])<=0)):
        raise ValueError('need ordered windows and a positive tolerance')
    visible={i:observations[i].dark_offset for i in ids if observations.get(i) is not None
             and observations[i].dark_offset is not None}
    if any(not np.isfinite(d) or d<=0. for d in visible.values()):
        raise ValueError('invalid dark band measurement')
    a,b=[np.array([visible[i] for i in window if i in visible]) for window in (approach,rollout)]
    def veto(status,change=None):
        return Result(status,len(a),len(b),change,{},None)
    if len(a)<8 or len(b)<5:
        return veto('sparse')
    center=np.median(a)
    change=float(np.median(b)-center)
    if abs(change)>tolerance:
        return veto('switch',change)
    if any(np.median(np.abs(x-np.median(x)))>.05 for x in (a,b)):
        return veto('unstable',change)
    allowed={i:observations[i].tire_offset for i,d in visible.items() if abs(d-center)<=.12}
    _,heights,fit=estimate(allowed,times,approach,rollout)
    if fit is None:
        return veto('fit',change)
    return Result('accepted',len(a),len(b),change,heights,fit)
