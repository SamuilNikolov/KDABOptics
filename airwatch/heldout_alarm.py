"""Temporal change features and grouped calibration from synchronized stereo tracks."""
import numpy as np

FEATURES=('level','short','change','trend','scaled')
QUANTILES=(.90,.95,1.)


def features(angle,ticks,sigma):
    """Values in radians. The scales are engineering references, not probabilities."""
    a=np.asarray(angle,float)
    ticks=np.asarray(ticks)
    if (a.ndim!=1 or not 0<sigma<np.inf or np.isinf(a).any() or ticks.ndim!=1
            or ticks.dtype.kind not in 'iu' or not len(ticks) or ticks[0]<59 or ticks[-1]>=len(a)
            or (ticks[1:]<=ticks[:-1]).any()):
        raise ValueError('invalid feature grid')
    k=ticks.astype(np.int64)+1
    good=np.isfinite(a)
    x=np.where(good,a/sigma,0.)
    def total(values):
        return np.r_[0.,np.cumsum(values)]
    size,sums,squares=map(total,(good,x,x*x))
    def window(start,end):
        n=size[end]-size[start]
        valid=n*2>=end-start
        count=np.maximum(n,1.)
        mean=(sums[end]-sums[start])/count
        variance=(squares[end]-squares[start])/count-mean**2
        return np.where(valid,mean,np.nan),np.sqrt(np.maximum(1.,variance)),n
    full,_,n=window(k-45,k)
    current,_,m=window(k-15,k)
    past,spread,_=window(k-60,k-15)
    near,_,_=window(k-30,k-15)
    far,_,_=window(k-45,k-30)
    diff=current-past
    return np.abs(np.stack((full*np.sqrt(n),current*np.sqrt(m),diff,
                            current-2*near+far,diff/spread)))


def calibrate(traces,groups,exclude,q):
    """Use only finite synchronized maxima from other underlying passages."""
    if (traces.ndim!=2 or len(traces)!=len(groups) or np.isinf(traces).any() or q not in QUANTILES):
        raise ValueError('unmatched training samples')
    eligible=[j for j,k in enumerate(groups) if k!=exclude and np.isfinite(traces[j]).any()]
    if len(set(groups[j] for j in eligible))<3:
        return None,eligible
    levels=np.nanmax(traces[eligible],axis=1)
    return float(np.quantile(levels,q,method='higher')),eligible


def crossing(x,limit):
    if limit is None or not np.isfinite(x).any():
        return -2
    where=np.flatnonzero(x>limit)
    return int(where[0]) if len(where) else -1
