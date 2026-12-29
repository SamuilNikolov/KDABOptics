"""Causal intersections of hidden delay bounds from received clock pairs."""
from dataclasses import dataclass

import numpy as np

from .age_envelope import CAMERA,CAP,NOISE
from .rolling_evidence import N
from .share_range import RANGES

# Memory length in receipt slots, permitted change in seconds per slot,
# maximum number of slots since the last measured time difference.
POLICIES={'single':(1,0.,0),'three':(3,0.,0),'five':(5,0.,0),
          'drift':(5,.075,0),'bridge1':(5,0.,1),'bridge3':(5,0.,3),
          'bridge_drift':(5,.075,1)}
CODES=('tag','bridge','none','lost','conflict')


@dataclass(frozen=True)
class Window:
    lo: np.ndarray
    hi: np.ndarray
    status: np.ndarray
    reset: np.ndarray
    n: np.ndarray


def filter_age(p,q,kept,rule,policy):
    """At each receipt use only its tag and nonexpired compatible past tags.

    No position, optical availability, future age or simulated truth is used.
    """
    if (p.ndim!=2 or p.shape[1]!=N or p.shape!=q.shape or kept.shape!=p.shape
            or kept.dtype.kind!='b' or not np.isfinite(p).all() or np.isinf(q).any()):
        raise ValueError('bad timing panel')
    lower,upper=RANGES[rule]
    span,rate,bridge=POLICIES[policy]
    p0,p1=p-NOISE,p+NOISE
    q0,q1=q-NOISE,q+NOISE
    seen=kept&np.isfinite(q)
    left=np.maximum(0.,(q0-p1)/(1.-lower))
    right=np.minimum(CAP,(q1-p0)/(1.-upper)) if upper<1. else np.full_like(left,CAP)
    bad=seen&((q1<p0-1.e-12)|(left>right+1.e-12))
    good=seen&~bad
    lo=np.full(p.shape,np.nan)
    hi=lo.copy()
    status=np.select([~kept,bad,good],[3,4,0],default=2).astype('u1')
    reset=bad.copy()
    count=np.zeros(p.shape,'u1')
    start=np.zeros(len(p),int)
    for j in range(N):
        # The latest tag may invalidate earlier evidence. Keep the current
        # feasible tag as the first observation in a new segment.
        k=np.arange(max(0,j+1-span),j+1)
        active=good[:,k]&(k>=start[:,None])
        pad=rate*(j-k)
        a=np.maximum(0.,np.where(active,left[:,k]-pad,0.).max(1))
        b=np.minimum(CAP,np.where(active,right[:,k]+pad,CAP).min(1))
        changed=good[:,j]&(a>b+1.e-12)
        reset[:,j]|=changed
        start[changed]=j
        start[bad[:,j]]=j+1
        active&=k>=start[:,None]
        a[changed]=left[changed,j]
        b[changed]=right[changed,j]
        count[:,j]=active.sum(1)
        use=good[:,j]
        borrow=kept[:,j]&~seen[:,j]&(active&((j-k)<=bridge)).any(1)
        status[borrow,j]=1
        low=p0[:,j]+a
        high=p1[:,j]+b
        low[use]=np.maximum(low[use],q0[use,j]+lower*a[use])
        high[use]=np.minimum(high[use],q1[use,j]+upper*b[use])
        if np.any((use|borrow)&(low>high+1.e-10)):
            raise ValueError('empty time interval')
        lo[:,j]=np.where(use|borrow,low-CAMERA,np.nan)
        hi[:,j]=np.where(use|borrow,np.maximum(low,high)+CAMERA,np.nan)
    return Window(lo,hi,status,reset,count)
