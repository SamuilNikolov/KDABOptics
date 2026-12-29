"""Distinct spatial alternatives from each of the original rear-view response maps."""
from math import hypot, log

import cv2
import numpy as np

from .rear_contrast import pairs
from .rear_match import D, SHAPE, SPANS, X, Y, Proposal, gradient, prepare

PER_SCALE=8
RADIUS=5
MAX_KEEP=12
CENTER=.18
LOG_SPAN=.24


def peaks(gray,ref,j):
    """Keep the original full-search winner and mask its neighborhood on each pass."""
    h,w=gray.shape
    H,W=round(h*D/SPANS[j]),round(w*D/SPANS[j])
    if H<SHAPE[0] or W<SHAPE[1]:
        return
    scaled=cv2.resize(gray,(W,H),interpolation=cv2.INTER_AREA if W<=w else cv2.INTER_LINEAR)
    a=prepare(scaled)
    light=cv2.matchTemplate(a,ref[0],cv2.TM_CCOEFF_NORMED)
    edge=cv2.matchTemplate(gradient(a),ref[1],cv2.TM_CCOEFF_NORMED)
    sig=cv2.GaussianBlur(a,(0,0),1.)
    background=np.minimum(np.minimum(np.roll(sig,4,0),np.roll(sig,-4,0)),
                          np.minimum(np.roll(sig,4,1),np.roll(sig,-4,1)))
    z=np.maximum(background-sig,0.)
    score,dy=pairs(z/(z+7.),*light.shape)
    surface=.4*((light+edge)*.5)+.6*score
    d=D*w/W
    for _ in range(PER_SCALE):
        _,s,_,(l,t)=cv2.minMaxLoc(surface)
        if s<=0.:
            break
        u=(l+X+.5)*w/W-.5
        v=(t+Y+.5)*h/H-.5
        offset=float(dy[t,l])*h/H
        yield Proposal(u-d/2.,v-offset,u+d/2.,v+offset,s,d)
        cv2.circle(surface,(l,t),RADIUS,0.,-1)


def distance(a,b):
    dx=(a.x1+a.x2)-(b.x1+b.x2)
    dy=(a.y1+a.y2)-(b.y1+b.y2)
    return hypot(dx,dy)/(a.spacing+b.spacing),abs(log(a.spacing/b.spacing))


def distinct(options):
    kept=[]
    for p in sorted(options,key=lambda x:-x.score):
        if all(d>=CENTER or s>=LOG_SPAN for d,s in (distance(p,q) for q in kept)):
            kept.append(p)
            if len(kept)==MAX_KEEP:
                break
    return kept


def candidates(gray,ref):
    return distinct(p for j in range(len(SPANS)) for p in peaks(gray,ref,j))
