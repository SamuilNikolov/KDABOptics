"""Require an independently visible, narrow bright stripe below the parallel dark band."""
from dataclasses import dataclass

import cv2
import numpy as np

from .flare_replay import estimate
from .flare_ruler import detect,gauge
from .surface_reference import Observation,confirm,trough


@dataclass(frozen=True)
class Stripe:
    pavement: Observation
    bright_m: float | None


def bright(image,measurement):
    """Projected distance from the green edge, in pixels, or no unique stripe."""
    if (image.dtype!=np.uint8 or image.ndim!=3 or image.shape[1:]!=(960,3)):
        raise ValueError('need a 960 pixel wide BGR strip')
    cols=np.arange(24,936)
    edge=measurement.border(cols)
    if not np.isfinite(edge).all() or edge.min()<0 or edge.max()>=len(image):
        return None
    rows=np.rint(edge).astype(int)
    limit=min(84,len(image)-1-rows.max())
    if limit<36:
        return None
    gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
    profile=np.median(gray[rows+np.arange(limit+1)[:,None],cols],axis=1)
    s=np.convolve(profile,[.2,.6,.2],mode='same')
    idx=np.arange(28,limit-7)
    above=s[idx]-np.maximum(s[idx-7],s[idx+7])
    candidates=idx[(above>=26.)&(s[idx]>s[idx-1])&(s[idx]>=s[idx+1])]
    if not len(candidates) or np.ptp(candidates)>5:
        return None
    k=candidates[np.argmax(s[candidates])]
    around=np.arange(k-4,k+5)
    weights=np.maximum(0.,s[around]-max(s[k-7],s[k+7]))
    return float(np.average(around,weights=weights))


def observe(image,aspect,track,threshold=43):
    m=detect(image,threshold)
    if m is None:
        return None
    tire=gauge(m,aspect,track)
    scale=(m.tires[1,0]-m.tires[0,0])*np.hypot(1.,aspect)/(aspect*track)
    dark=trough(image,m)
    stripe=bright(image,m)
    pavement=Observation(tire,None if dark is None else dark/scale)
    if dark is None or stripe is None or stripe-dark<10.:
        return Stripe(pavement,None)
    return Stripe(pavement,stripe/scale)


def compare(obs,times,approach,rollout,tolerance=.075):
    """Check each feature and retain only times that pass both screens."""
    dark={i:x.pavement for i,x in obs.items() if x is not None}
    light={i:Observation(x.pavement.tire_offset,x.bright_m)
           for i,x in obs.items() if x is not None}
    a=confirm(dark,times,approach,rollout,tolerance=tolerance)
    b=confirm(light,times,approach,rollout,tolerance=tolerance)
    if a.fit is None or b.fit is None:
        return a,b,{},None
    ids=[*approach,*rollout]
    def valid(data):
        center=np.median([data[i].dark_offset for i in approach
                          if i in data and data[i].dark_offset is not None])
        return {i for i in ids if i in data and data[i].dark_offset is not None
                and abs(data[i].dark_offset-center)<=.12}
    shared=valid(dark)&valid(light)
    if len(shared&set(approach))<8 or len(shared&set(rollout))<5:
        return a,b,{},None
    _,h,fit=estimate({i:dark[i].tire_offset for i in shared},times,approach,rollout)
    return a,b,h if fit else {},fit
