"""Vectorized replay of Rapid for uninterrupted, already linked 5 Hz synthetic tracks."""
import numpy as np

from .displacement import Offset
from .prior_scatter import MEDIAN3, PriorScatter

METHODS = ('nominal','fast','peak')


def factors(t,points):
    """Recent and delayed median for each injected report series independently."""
    q,n,_ = points.shape
    dt = np.diff(t)
    u = dt[1:]/(dt[:-1]+dt[1:])
    v = dt[:-1]/(dt[:-1]+dt[1:])
    corr = .9**(dt/.2)
    p,b = corr[:-1],corr[1:]
    var = u*u+1+v*v-2*u*p-2*v*b+2*u*v*p*b
    x = u[:,None]*points[:,:-2]-points[:,1:-1]+v[:,None]*points[:,2:]
    ratios = np.linalg.norm(x,axis=2)/(3*np.sqrt(var)*MEDIAN3)
    model = PriorScatter(5)

    def running(length,minimum,lag,default):
        arr = np.full((q,n),default)
        for size in range(minimum,min(length,n-1-lag)):
            arr[:,1+size+lag] = np.median(ratios[:,:size],axis=1)
        if n>=length+2+lag:
            blocks = np.lib.stride_tricks.sliding_window_view(ratios[:,:n-2-lag],length,axis=1)
            arr[:,1+length+lag:] = np.median(blocks,axis=2)
        return np.clip(arr,1.,4.)

    prior = running(model.scales.maxlen,12,model.lag,1.)
    recent = running(10,6,0,1.)
    fast = np.maximum(prior,recent)
    fast[:,:7] = 2.
    peak = recent.copy()
    for j in range(1,n):
        peak[:,j] = np.maximum(peak[:,j-1]-.05,peak[:,j])
    slow = prior.copy()
    slow[:,:13+model.lag] = 2.
    return dict(nominal=np.ones_like(prior),fast=fast,peak=np.maximum(peak,slow))


def norm(v):
    return np.linalg.norm(v,axis=-1)


def rolling(values,start):
    """Mean over the exact jittered packet support, including the current sample."""
    sums = np.cumsum(values,axis=1)
    previous = np.concatenate((np.zeros_like(sums[:,:1]),sums),axis=1)[:,start]
    count = np.arange(1,len(start)+1)-start
    return (sums-previous)/count.reshape((1,-1)+(1,)*(values.ndim-2))


def distance(delta,velocity):
    speed2 = np.sum(velocity**2,axis=-1)
    tau = np.sum(delta*velocity,axis=-1)/np.where(speed2>0,speed2,1.)
    return norm(delta-velocity*np.clip(tau,-.25,.25)[...,None])


def compare(t,rays,points):
    """Local ENU relative to a fixed eye. No labels, aircraft state or onset time."""
    t,r,p = (np.asarray(x,float) for x in (t,rays,points))
    if (t.ndim!=1 or not 6<=len(t)<=512 or r.shape!=(len(t),3) or p.ndim!=3
            or not 1<=len(p)<=256 or p.shape[1:]!=r.shape
            or not all(np.isfinite(x).all() for x in (t,r,p))
            or np.any(np.abs(norm(r)-1)>1.e-6)
            or np.any(np.abs(np.diff(t)-.2)>.04)):
        raise ValueError('expected contiguous 5 Hz bearings and report arrays')
    ray = r/norm(r)[:,None]
    right = np.cross(ray,[0.,0.,1.])
    if np.any(norm(right)<1.e-6) or np.any(np.sum(p*ray,axis=2)<=0):
        raise ValueError('unsupported optical geometry')
    right /= norm(right)[:,None]
    b = np.stack((right,np.cross(right,ray)),axis=1)
    d = norm(p)
    model = Offset(report_hz=5)
    start = np.searchsorted(t,t-model.window-1.e-7)
    count = np.arange(1,len(t)+1)-start
    span = t-t[start]
    valid = (count>=model.minimum)&(span>=.9)
    variance = np.empty(len(t))
    for j,left in enumerate(start):
        stamps = t[left:j+1]
        variance[j] = model.sigma**2*np.mean(model.rho**(np.abs(stamps[:,None]-stamps)/.2))
    var = variance + model.random**2*rolling(d*d,start)/count + (model.fixed*rolling(d,start))**2
    drift = np.cross(b[:,1],b[:,0])
    motion = np.einsum('ijk,ik->ij',b,drift-drift[start])
    velocity = motion*(d/np.where(span>0,span,1.))[...,None]
    center = rolling(np.einsum('ijk,qik->qij',b,p),start)
    nearest = distance(center,velocity)
    scale = np.sqrt(var)
    rules = {}
    for k,f in factors(t,p).items():
        radius = 4.*scale*f
        vote = (nearest>radius)&valid
        persistent = vote.copy()
        persistent[:,0] = False
        persistent[:,1:] &= vote[:,:-1]
        rules[k] = dict(radius=radius,active=persistent)
    return dict(start=start,valid=valid,center=center,velocity=velocity,
                scale=scale,nearest=nearest,rules=rules)
