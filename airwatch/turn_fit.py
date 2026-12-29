"""Causal polynomial fits to noisy stereo points. No motion labels or aircraft parameters."""
from dataclasses import dataclass

import numpy as np

FPS=30
# span in 30 Hz samples, polynomial degree, acceleration penalty in seconds^4
FITS={'line2':(60,1,0.), 'line1':(30,1,0.), 'curve2':(60,2,0.),
      'curve4':(120,2,0.), 'soft2':(60,2,.15)}
REASONS=('ok','no_observation','too_few','short_span','scatter','speed','climb')


@dataclass(frozen=True)
class Fit:
    state: np.ndarray
    status: np.ndarray
    samples: np.ndarray
    p90_m: np.ndarray


def fit(points, slots, method):
    """Fit input shaped (draw, exposure, ENU) using exposure indices and the current sample."""
    x=np.asarray(points,float)
    ticks=np.asarray(slots)
    if (method not in FITS or x.ndim!=3 or x.shape[-1]!=3 or np.isinf(x).any()
            or ticks.ndim!=1 or ticks.dtype.kind not in 'iu' or not len(ticks)
            or (ticks[1:]<=ticks[:-1]).any() or ticks[-1]>=x.shape[1]):
        raise ValueError('bad grid or 3D state')
    span,degree,weight=FITS[method]
    if ticks[0]<span:
        raise ValueError('need full warm-up')
    k=np.arange(-span,1)
    t=k/FPS
    rows=x[:,ticks[:,None]+k,:]
    available=np.isfinite(rows).all(-1)
    if not np.array_equal(available,np.isfinite(rows).any(-1)):
        raise ValueError('partly observed point')
    n=available.sum(-1)
    reasons=np.zeros(n.shape,np.uint8)
    def reject(mask,name):
        reasons[(reasons==0)&mask]=REASONS.index(name)
    reject(~available[:,:,-1],'no_observation')
    reject(n<max(12,round(.4*span)),'too_few')
    reject(~available[:,:,:span//2+1].any(-1),'short_span')
    design=np.column_stack((np.ones_like(t),t,.5*t*t))[:,:degree+1]
    gram=available@(design[:,:,None]*design[:,None,:]).reshape(len(t),-1)
    gram=gram.reshape(*n.shape,degree+1,degree+1)
    if weight:
        gram[...,2,2]+=weight
    gram[reasons!=0]=np.eye(degree+1)
    rhs=np.swapaxes(design,0,1)@np.where(available[...,None],rows,0.)
    coeff=np.linalg.solve(gram,rhs)
    distance=np.linalg.norm(rows-design@coeff,axis=-1)
    # Match linear interpolation of the 90th percentile while preserving empty windows.
    sorted_err=np.sort(distance,axis=-1)
    index=np.maximum(0,n-1)*.9
    lower=np.floor(index).astype(int)
    def at(j):
        return np.take_along_axis(sorted_err,j[...,None],axis=-1)[...,0]
    p90=at(lower)+(index-lower)*(at(np.ceil(index).astype(int))-at(lower))
    p90[reasons!=0]=np.nan
    reject(p90>15.,'scatter')
    reject(np.linalg.norm(coeff[...,1,:],axis=-1)>110.,'speed')
    reject(np.abs(coeff[...,1,2])>12.,'climb')
    state=coeff[...,:2,:].copy()
    state[reasons!=0]=np.nan
    return Fit(state,reasons,n,p90)


def course(velocity):
    return np.degrees(np.arctan2(velocity[...,0],velocity[...,1]))


def wrapped(deg):
    return (deg+180.)%360.-180.


def scores(est,truth,rate,baseline_deg):
    """Ground track angle and local constant-rate equivalent lag, only for a measurable turn."""
    if (est.ndim!=4 or est.shape[1:]!=truth.shape or truth.shape[1:]!=(2,3)
            or rate.shape!=(len(truth),) or not np.isfinite(rate).all()
            or not np.isfinite(truth).all() or not np.isfinite(baseline_deg)):
        raise ValueError('bad scoring arrays')
    delta=est-truth
    a,b=est[:,:,1],truth[:,1]
    def mag(x):
        return np.linalg.norm(x,axis=-1)
    ground=mag(a[...,:2])
    true_speed=mag(b[:,:2])
    resolved=(ground>=8.)&(true_speed>=8.)
    error=np.where(resolved,wrapped(course(a)-course(b)),np.nan)
    lag=-error/np.where(np.abs(rate)>=1.,rate,np.nan)
    runway=np.where(resolved,wrapped(baseline_deg-course(b)),np.nan)
    return np.stack((mag(delta[:,:,0]),ground-true_speed,delta[:,:,0,2],delta[:,:,1,2],
                     error,lag,runway),axis=-1)
