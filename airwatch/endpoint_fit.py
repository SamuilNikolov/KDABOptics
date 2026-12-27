"""Estimate a persistent step without excluding the first or last increment."""
import numpy as np

from .epoch_shift import GAP,HISTORY
from .split_scan_model import owners

RULES = ('interior','first','last','both','flat','drift','sum')


def stats(batch,drift=False):
    t,p,v = batch[:,:,2],batch[:,:,3:6],batch[:,:,6:9]
    dt = np.diff(t,axis=1)
    if ((dt<.25).any() or (dt>GAP).any() or not np.isfinite(batch).all()
            or (batch[:,:,0]!=1.).any() or (batch[:,1:,1]!=0.).any()):
        raise ValueError('invalid contiguous prefix')
    direction = v.mean(1)
    norm = np.linalg.norm(direction,axis=1)
    if (norm<1.).any():
        raise ValueError('unstable motion')
    direction /= norm[:,None]
    speed = (v*direction[:,None,:]).sum(2)
    length = np.linalg.norm(v,axis=2)
    if (length<8.).any() or (length>90.).any() or (speed<.94*length).any():
        raise ValueError('outside step fit geometry')
    displacement = np.diff(p,axis=1)-.5*dt[:,:,None]*(v[:,1:]+v[:,:-1])
    increments = (displacement*direction[:,None,:]).sum(2)
    gap = abs(t[:,:,None]-t[:,None,:])
    jitter = .05 if drift else .09
    cov = 9.*np.exp(-gap/1.9)+speed[:,:,None]*speed[:,None,:]*(.05**2+jitter**2*np.exp(-gap/.52))
    noise = np.diff(np.diff(cov,axis=1),axis=2)
    half = .5*(np.eye(t.shape[1])[:-1]+np.eye(t.shape[1])[1:])
    vel = np.broadcast_to(.25*np.eye(t.shape[1])+.45**2,cov.shape)
    if drift:
        vel = vel+1.5**2*np.exp(-gap/4.)
    noise += dt[:,:,None]*dt[:,None,:]*(half@vel@half.T)
    precision = np.linalg.inv(noise+.01*np.eye(dt.shape[1]))
    return increments,(precision@increments[:,:,None])[:,:,0],np.diagonal(precision,axis1=1,axis2=2)


def posterior(rhs,precision,left=0,right=None,width=35.):
    """Average the step estimate over candidate split positions."""
    if rhs.shape!=precision.shape or rhs.ndim!=2 or not 0.<width<=1.e6:
        raise ValueError('invalid split model')
    score = rhs[:,left:right]
    prec = precision[:,left:right]
    if not score.shape[1] or not np.isfinite([prec,score]).all() or (prec<=0.).any():
        raise ValueError('invalid candidate set')
    var = 1./(prec+1./width**2)
    weight = .5*(var*score**2+np.log(var))
    mass = np.exp(weight-weight.max(1,keepdims=True))
    return (score*var*mass).sum(1)/mass.sum(1)


def fit(batch):
    if batch.ndim!=3 or not 5<=batch.shape[1]<=HISTORY or batch.shape[2]<9:
        raise ValueError('need five to twelve linked fixes')
    y,rhs,p = stats(batch)
    _,r2,p2 = stats(batch,True)
    return dict(interior=posterior(rhs,p,1,-1),first=posterior(rhs,p,0,-1),
                last=posterior(rhs,p,1),both=posterior(rhs,p),
                flat=posterior(rhs,p,width=1.e6),drift=posterior(r2,p2),
                sum=y.sum(axis=1))


def estimates(rows,ns,selected):
    """Read only the contiguous suffix ending at each selected release."""
    if (len(rows)!=ns.sum() or selected.shape!=(len(rows),) or selected.dtype!=bool
            or (ns<0).any()):
        raise ValueError('different row layout')
    idx = owners(ns)
    n = np.arange(len(rows))
    previous = np.maximum(0,n-1)
    reset = (idx!=idx[previous])|(rows[:,1]>0.)|(rows[previous,0]==0.)
    count = np.minimum(HISTORY,n-np.maximum.accumulate(np.where(reset,n,0))+1)
    if np.any(selected&(count<5)):
        raise ValueError('short prefix selected')
    predictions = {k:np.zeros(len(rows)) for k in RULES}
    for size in range(5,HISTORY+1):
        ix = np.flatnonzero(selected&(count==size))
        for offset in range(0,len(ix),1024):
            stop = ix[offset:offset+1024]
            batch = rows[stop[:,None]-np.arange(size)[::-1]]
            for k,v in fit(batch).items():
                predictions[k][stop] = v
    return predictions


def constrain(candidates,d):
    """Keep the original lower limit and sign even if a new fit disagrees."""
    return {k:np.sign(d)*np.maximum(abs(d),np.sign(d)*v) for k,v in candidates.items()}
