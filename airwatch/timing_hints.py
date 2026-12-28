"""Compare displacement intervals with incomplete per-position age estimates."""
from dataclasses import dataclass
import warnings

import numpy as np

from .age_interval import decisions

METHODS=('point','unknown','overlap','hint','hint_overlap','wide')
FOLLOWUP=('guard',)


@dataclass(frozen=True)
class Evidence:
    lower: np.ndarray
    upper: np.ndarray
    eligible: np.ndarray

    def classify(self,shift=0.):
        labels=decisions(self.lower+shift,self.upper+shift)
        labels['conflict']=self.eligible&labels['missing']
        labels['missing']=~self.eligible
        return labels


def timing(reading,half_width):
    """Intersect timing hints with physical bounds. NaN means no reading."""
    h=np.asarray(reading,float)
    if (not np.isfinite(half_width) or half_width<0. or
            np.any((h<0.)|(h>.8))):
        raise ValueError('invalid age hint or tolerance')
    return (np.where(np.isnan(h),0.,np.maximum(h-half_width,0.)),
            np.where(np.isnan(h),.8,np.minimum(h+half_width,.8)))


def consensus(lower,upper,valid,margin=8.):
    """Hull of all intersections after discarding a single valid report.

    For short windows only. Retain disconnected possibilities conservatively.
    Insufficient support and empty intersections both yield NaN endpoints.
    """
    a,b,ok=np.broadcast_arrays(np.asarray(lower,float),np.asarray(upper,float),
                               np.asarray(valid,bool))
    if (a.ndim<1 or not 1<=a.shape[-1]<=32 or not np.isfinite(margin) or margin<0.
            or np.any(ok&((a>b)|~np.isfinite(a)|~np.isfinite(b)))):
        raise ValueError('invalid displacement interval')
    # Row i retains every valid column except i. Exclude empty padding rows.
    mask=ok[...,None,:]&~np.eye(a.shape[-1],dtype=bool)
    lo=np.max(np.where(mask,a[...,None,:],-np.inf),axis=-1)-margin
    hi=np.min(np.where(mask,b[...,None,:],np.inf),axis=-1)+margin
    possible=ok&(lo<=hi)&(ok.sum(axis=-1,keepdims=True)>=3)
    left=np.min(np.where(possible,lo,np.inf),axis=-1)
    right=np.max(np.where(possible,hi,-np.inf),axis=-1)
    return np.where(left<=right,left,np.nan),np.where(left<=right,right,np.nan)


def median(values,ok):
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore',message='All-NaN slice encountered',category=RuntimeWarning)
        return np.nanmedian(np.where(ok,values,np.nan),axis=-1)


def infer(delta,speed,t,usable,hints,method):
    """Use an early clock fit and late along-track residuals in metres.

    A position time hint is an estimated *change* in age since calibration.
    The receiver clock offset is not included. No truth or aircraft ID enters.
    """
    if method not in METHODS+FOLLOWUP:
        raise ValueError('unknown method')
    d,v,ts,ok,h=np.broadcast_arrays(np.asarray(delta,float),np.asarray(speed,float),
        np.asarray(t,float),np.asarray(usable,bool),np.asarray(hints,float))
    if (ts.ndim<1 or not 1<=ts.shape[-1]<=32 or not np.isfinite(ts).all()
            or np.any(np.diff(ts,axis=-1)<=0.)):
        raise ValueError('need an ordered short history')
    good=ok&np.isfinite(d)&np.isfinite(v)&(v>=8.)
    early=good&(ts>=1.3)&(ts<6.7)
    late=good&(ts>=9.3)&(ts<14.7)
    eligible=(early.sum(axis=-1)>=3)&(late.sum(axis=-1)>=3)
    lag=np.clip(median(d/np.maximum(v,8.),early),-.5,.5)
    base=d-lag[...,None]*v
    if method=='point':
        low,high=0.,0.
    elif method in ('unknown','overlap'):
        low,high=0.,.8
    else:
        low,high=timing(np.where(late,h,np.nan),.35 if method in ('wide','guard') else .05)
        if method=='guard':
            # A reading consistent with an uninitialized zero is untrusted.
            # This necessarily throws away some genuinely fresh information.
            high=np.where(h<=.05,.8,high)
    left,right=base+v*low,base+v*high
    supported=late&eligible[...,None]
    if method in ('hint_overlap','overlap'):
        lo,hi=consensus(left,right,supported)
    else:
        lo,hi=median(left,supported),median(right,supported)
    return Evidence(lo,hi,eligible)
