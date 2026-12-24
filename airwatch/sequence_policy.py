"""One-way candidate rules. Inputs are observations and elapsed times only."""
from dataclasses import dataclass

import numpy as np

from .sequence_fit import K,infer
from .transfer_model import predict


@dataclass
class Decision:
    score: np.ndarray
    distance: np.ndarray
    depth: int = 1


def previous_indices(idx,dt,x):
    # All windows (including weak ones) are retained. Two releases can coincide
    # after network reordering, so zero elapsed time is legal.
    same = np.r_[False,(idx[1:]==idx[:-1]) & (dt[1:]<=2.6) & (x[1:,1]*x[:-1,1]>0.)]
    return same


def rules(idx,dt,x,model,nets):
    """Vectorized causal rules. No truth values, clip names or absolute time inputs."""
    if not (np.isfinite(dt).all() and np.all(dt>=0.) and len(idx)==len(dt)==len(x)):
        raise ValueError('expected nonnegative elapsed times')
    logit,q = predict(x[:,:K],model)
    optical = x[:,13]>2.
    score = np.where(optical & (abs(x[:,0])>=2.5),logit,-np.inf)
    yield 'first',Decision(score,q[:,1])
    yield 'mature',Decision(np.where(x[:,9]>=3,score,-np.inf),q[:,1])
    same = previous_indices(idx,dt,x)
    previous = np.r_[-np.inf,score[:-1]]
    pair = np.where(same,np.minimum(score,previous),-np.inf)
    yield 'twice',Decision(pair,q[:,1],2)
    triple = np.minimum(pair,np.r_[-np.inf,pair[:-1]])
    yield 'three',Decision(triple,q[:,1],3)
    stable = np.r_[False,x[1:,9]==x[:-1,9]+1]
    yield 'stable',Decision(np.where(stable,pair,-np.inf),q[:,1],2)
    # A candidate can shift the fitted boundary as mixed samples leave the window.
    # Keep both distances online, independent of the magnitude used for scoring.
    mean = .5*(q[:,1]+np.r_[q[0,1],q[:-1,1]])
    yield 'average',Decision(pair,mean,2)
    for mode,net in nets.items():
        logit,q = infer(x,net)
        camera = np.where(optical,logit,-np.inf)
        if mode=='motion':
            yield 'unlinked_motion',Decision(logit,q[:,1])
        yield mode,Decision(camera,q[:,1])
        if mode=='history':
            both = np.where(same,np.minimum(camera,np.r_[-np.inf,camera[:-1]]),-np.inf)
            yield 'history_twice',Decision(both,q[:,1],2)


def revisions(idx,dt,x,score,cut,values,span=3.):
    """Last compatible update within a fixed horizon, keeping first alarm immutable.

    Return candidate indices for first and latest. Each report can revise at arrival.
    No synthetic timeout or backdated announcement is needed.
    """
    from .transfer_eval import first
    first_hit = first(idx,score>cut,int(idx.max())+1)
    positions = np.arange(len(idx))
    origin = first_hit[idx]
    elapsed = np.cumsum(np.where(np.r_[True,idx[1:]!=idx[:-1]],0.,dt))
    lag = elapsed-elapsed[origin]
    valid = ((origin>=0) & (positions>=origin) & (lag<=span+1.e-7) &
             (score>cut) & (x[:,1]*x[origin,1]>0.) & np.isfinite(values))
    latest = np.full(len(first_hit),-1,dtype=int)
    np.maximum.at(latest,idx[valid],positions[valid])
    return first_hit,latest
