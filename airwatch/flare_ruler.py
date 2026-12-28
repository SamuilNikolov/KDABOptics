"""Retrospective clearance ruler for a side-on pass with a visible grass boundary.

Input is a 960 px wide lower strip, in BGR. The far wheel is on the right.
This is a scene-specific experiment. There is no radio, smoke or UTC input.
"""
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class Measure:
    slope: float
    intercept: float
    support: int
    tires: np.ndarray

    def border(self,x):
        return self.intercept+self.slope*np.asarray(x)

    def offset(self):
        return self.border(self.tires[:,0])-self.tires[:,1]


def border(crop,adaptive=False):
    """Find a long, approximately horizontal green-to-neutral transition."""
    h,w=crop.shape[:2]
    b,g,r=cv2.split(crop.astype(np.float32))
    c=g-.5*(r+b)
    if adaptive:
        # Local difference suppresses a slowly varying color cast. Require
        # positive contrast over the boundary, even in the normalized case.
        c=cv2.blur(c,(7,3))
        high=cv2.dilate(c,np.ones((19,1),np.uint8))
        low=cv2.erode(c,np.ones((19,1),np.uint8))
        span=high-low
        c=np.where(span>=8.,22.*(c-low)/np.maximum(span,8.),11.)
    # One vote per candidate column and row, separated horizontally by 8 px.
    c=cv2.blur(c,(9,3))[:,4::8]
    crossing=(c[:-1]>=11.)&(c[1:]<11.)
    y,x=np.nonzero(crossing)
    keep=(y>=8)&(y<h-9)
    y,x=y[keep],x[keep]
    if adaptive:
        c0=(g-.5*(r+b))
        c0=cv2.blur(c0,(9,3))[:,4::8]
        keep=(c0[y-7,x]-c0[y+7,x]>9.)&(c0[y-7,x]>7.)
    else:
        keep=(c[y-7,x]>15.)&(c[y+7,x]<7.)
    y,x=y[keep],x[keep]
    if len(y)<36:
        return None
    yy=y+(c[y,x]-11.)/(c[y,x]-c[y+1,x])
    u=x*8+4
    # Accumulate line support before refining slope with observed pixels.
    peaks=[]
    for m in np.arange(-.032,.033,.002):
        d=yy-m*(u-w/2)
        hist=np.bincount(np.rint(d+32).astype(int),minlength=h+64)
        votes=np.convolve(hist,[1,1,1],mode='same')
        for j in np.flatnonzero(votes>=36):
            peaks.append((j,votes[j],m))
    if not peaks:
        return None
    # The apron can have another grass strip. Prefer the nearest fully
    # supported line, then refine within a narrow band about that peak.
    low=max(p[0] for p in peaks)
    j,_,m=max((p for p in peaks if p[0]>=low-6),key=lambda p:p[1])
    use=np.abs(yy-m*(u-w/2)+32-j)<1.5
    for _ in range(3):
        if len(np.unique(u[use]))<36 or np.ptp(u[use])<.5*w:
            return None
        slope,intercept=np.polyfit(u[use],yy[use],1)
        use=np.abs(yy-(slope*u+intercept))<2.
    support=len(np.unique(u[use]))
    if support<36 or np.ptp(u[use])<.5*w or abs(slope)>.033:
        return None
    return float(slope),float(intercept),support


def wheels(crop,threshold):
    """Isolate two compact paired-wheel silhouettes, ignoring thin struts."""
    gray=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY)
    if threshold is None:
        # Normalize local black level under a horizontal glare gradient.
        blocks=gray.reshape(len(gray),10,96)
        lo,hi=np.percentile(blocks,[2,70],axis=(0,2))
        cut=np.interp(np.arange(960),48+96*np.arange(10),lo+.32*(hi-lo))
        mask=(gray<cut).astype(np.uint8)
        mask=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8))
    else:
        mask=(gray<threshold).astype(np.uint8)
    kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(17,17))
    opened=cv2.morphologyEx(mask,cv2.MORPH_OPEN,kernel)
    n,labels,stats,_=cv2.connectedComponentsWithStats(opened)
    candidates=[]
    for k in range(1,n):
        x,y,w,h,count=stats[k]
        if (not 50<=w<=95 or not 39<=h<=87 or not .90<=w/h<=1.70
                or count<.56*w*h or x<=0 or y<=0
                or x+w>=crop.shape[1] or y+h>=crop.shape[0]):
            continue
        # Estimate bottom from the central 60% of columns. Avoid single-pixel tails.
        blob=labels[y:y+h,x+w//5:x+w-w//5]==k
        bottom=y+h-1-np.argmax(blob[::-1],axis=0)
        if np.quantile(bottom,.85)-np.quantile(bottom,.15)>5.:
            continue
        candidates.append((x+(w-1)*.5,np.quantile(bottom,.75),w))
    pairs=[(a,b) for a in candidates for b in candidates if 130<=b[0]-a[0]<=260
           and abs(b[1]-a[1])<15 and .8<a[2]/b[2]<1.25]
    return np.array(pairs[0]) if len(pairs)==1 else None


def detect(image,threshold=43):
    if (image.dtype!=np.uint8 or image.ndim!=3 or image.shape[1:]!=(960,3)
            or not 100<=len(image)<=360):
        raise ValueError('need a lower strip of 100 to 360 rows at width 960')
    line=border(image,adaptive=threshold is None)
    if line is None:
        return None
    tires=wheels(image,threshold)
    if tires is None:
        return None
    return Measure(*line,tires)


def gauge(m,aspect,track):
    """Two signed offsets in metres. The aspect is forward / lateral range."""
    if (not np.isfinite([aspect,track]).all() or aspect<.35 or track<=0):
        raise ValueError('need known track and an oblique rear view')
    delta=m.tires[1,0]-m.tires[0,0]
    scale=delta*np.hypot(1.,aspect)/(aspect*track)
    if not np.isfinite(scale) or scale<=0:
        raise ValueError('invalid projection scale')
    return m.offset()/scale


def reference(rows):
    """Later grounded offsets are necessary for a retrospective measurement."""
    offsets=np.asarray(rows,float)
    if (offsets.ndim!=2 or offsets.shape[1]!=2 or len(offsets)<5
            or not np.isfinite(offsets).all()):
        return None
    zero=np.median(offsets,axis=0)
    if np.max(np.median(abs(offsets-zero),axis=0))>.05:
        return None
    return zero


def clearance(offset,zero):
    """Abstain for strong wheel disagreement or an implausible edge change."""
    if zero is None or offset is None:
        return None
    delta=np.asarray(offset)-zero
    if (delta.shape!=(2,) or not np.isfinite(delta).all()
            or abs(delta[0]-delta[1])>.12 or np.mean(delta)<-.12):
        return None
    return float(np.mean(delta))


def descent(t,h):
    """Fit a straight descent to the observed segment only, with no time anchor."""
    t,h=np.asarray(t,float),np.asarray(h,float)
    if (t.ndim!=1 or h.shape!=t.shape or not np.isfinite([t,h]).all()
            or len(t)<8 or np.ptp(t)<.4 or (np.diff(t)<=0).any()):
        return None
    m,q=np.polyfit(t-t[0],h,1)
    if m>=-.2:
        return None
    predicted=t[0]-q/m
    if not t[0]<=predicted<=t[-1]+.25:
        return None
    rms=np.sqrt(np.mean((m*(t-t[0])+q-h)**2))
    return float(-m),float(predicted),float(rms)
