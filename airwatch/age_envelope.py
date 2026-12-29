"""Bound auxiliary age errors that may share part of the primary hidden delay."""
import numpy as np

from .rolling_evidence import N

# (maximum shared fraction, maximum extra under-reading, maximum extra over-reading)
LIMITS={'anchor':None,'short100':(0.,.1,0.),'sym100':(0.,.1,.1),
        'share10':(.1,0.,0.),'share50':(.5,0.,0.),'share100':(1.,0.,0.),
        'short750':(0.,.75,0.)}
CAP=1.5
NOISE=.05
CAMERA=.02


def bounds(primary,tag,rule):
    """Tight time range for each reading. Missing and contradictory times cannot vote.

    Let b denote the actual base age and h the hidden age in [0,CAP].
    The two noise-free times are b and b+(1-r)*h for some r in [0,R].
    Rectangular timestamp jitter and any additive error are allowed before
    intersecting the feasible set. Camera error is applied only afterward.
    """
    if (primary.ndim!=2 or primary.shape!=tag.shape or tag.shape[1]!=N
            or not np.isfinite(primary).all() or np.isinf(tag).any()):
        raise ValueError('invalid time channels')
    if LIMITS[rule] is None:
        return tag-NOISE-CAMERA,tag+NOISE+CAMERA,np.zeros_like(tag,bool)
    share,short,long=LIMITS[rule]
    p0,p1=primary-NOISE,primary+NOISE
    q0,q1=tag-NOISE-long,tag+NOISE+short
    lo=np.maximum(p0,q0)
    # A = b+h <= q1+r*h. Also (1-r)*A <= q1-r*b.
    hi=np.minimum(p1+CAP,q1+share*CAP)
    if share<1.:
        hi=np.minimum(hi,(q1-share*p0)/(1.-share))
    conflict=(p0>q1+1.e-12)|(hi<lo-1.e-12)
    return np.where(conflict,np.nan,lo-CAMERA),np.where(conflict,np.nan,np.maximum(hi,lo)+CAMERA),conflict


def project(inputs,limits):
    report,station,speed,frame=inputs
    lo,hi,_=limits
    if (any(x.shape!=lo.shape for x in (*inputs,hi)) or np.any(
            np.isfinite(station)&(~np.isfinite(frame+speed+report)|(speed<8.)))):
        raise ValueError('unexpected optical inputs')
    center=report-station
    return center[...,None]+speed[...,None]*(frame[...,None]+np.stack([lo,hi],axis=-1))
