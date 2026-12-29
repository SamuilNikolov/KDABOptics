"""Estimate a late position interval from measured times, without state truth."""
from dataclasses import dataclass
from math import isfinite
import numpy as np

from .timing_hints import median

RULES=('tagged','reserve','one','two')
STATUS=('supported','too_few_tags','inconsistent_tags')


@dataclass(frozen=True)
class Window:
    lower_m: np.ndarray
    upper_m: np.ndarray
    status: np.ndarray
    tagged: np.ndarray
    correction_min_s: np.ndarray
    correction_max_s: np.ndarray


def infer(delta,speed,used,frame,primary,witness,radius,policy):
    """Each row is one completed late window. Earlier support is checked upstream.

    Times in seconds. Primary tag uncertainty is 50 ms in addition to an unknown
    nonnegative age of at most a second. Exposure uncertainty is 20 ms. A NaN
    denotes an unavailable independent tag. No positions enter the age bounds.
    """
    if policy not in RULES or not isfinite(radius) or radius<0:
        raise ValueError('bad rule or tag bound')
    d,v,ok,e,p,w=np.broadcast_arrays(np.asarray(delta,float),np.asarray(speed,float),
        np.asarray(used,bool),np.asarray(frame,float),np.asarray(primary,float),np.asarray(witness,float))
    if (d.ndim!=2 or d.shape[1]!=5 or np.any(ok.sum(-1)<3) or
            np.any(ok&(~np.isfinite(d)|~np.isfinite(v)|(v<8.)|
                       ~np.isfinite(e)|~np.isfinite(p)|np.isinf(w)))):
        raise ValueError('requires a supported five-report window')
    present=ok&np.isfinite(w)
    n=present.sum(-1)
    offset=w-p
    # Bounds for a common extra age, from independently matched timestamps.
    lo=np.maximum(0.,np.max(np.where(present,offset-(.05+radius),-np.inf),axis=1))
    hi=np.minimum(1.,np.min(np.where(present,offset+(.05+radius),np.inf),axis=1))
    status=np.zeros_like(n,dtype=np.uint8)
    if policy=='tagged':
        ok=present
        status[n<3]=1
    if policy in ('one','two'):
        status[n<(1 if policy=='one' else 2)]=1
        status[(status==0)&(lo>hi+1e-12)]=2
        fallback_lo=p-.05+lo[:,None]
        fallback_hi=p+.05+np.maximum(hi,lo)[:,None]
    else:
        fallback_lo=p-.05
        fallback_hi=p+1.05
    low=e-.02+np.where(present,w-radius,fallback_lo)
    high=e+.02+np.where(present,w+radius,fallback_hi)
    mask=ok&(status==0)[:,None]
    a=median(d+v*low,mask)
    b=median(d+v*high,mask)
    if np.any((status==0)&(~np.isfinite(a)|~np.isfinite(b)|(a>b))):
        raise ValueError('bad estimate')
    return Window(a,b,status,n,lo,hi)
