"""Learn where image measurements lie relative to a 3D point, using training views only."""
from collections import Counter
from dataclasses import dataclass

import numpy as np

METHODS=('anchor','center','center_x','offset','ridge','ridge_x','projected')
LAMBDA=.05
CAP=.25


def features(pixels,lens):
    """Input columns are anchor xy, box center xy, width and height in pixels."""
    p=np.asarray(pixels,float)
    if p.ndim!=2 or p.shape[1]!=6 or not np.isfinite(p).all() or np.any(p[:,4:]<=0):
        raise ValueError('invalid image geometry')
    return np.column_stack(((p[:,2:4]-p[:,:2])/p[:,4:],np.log(p[:,4:]),
                            (p[:,:2]-lens.center)/lens.f))


@dataclass(frozen=True)
class Model:
    mean: np.ndarray
    spread: np.ndarray
    offset: np.ndarray
    coefficients: np.ndarray

    def predict(self,pixels,lens,rule):
        x=features(pixels,lens)
        anchor=pixels[:,:2]
        if rule=='anchor':
            return anchor.copy()
        if rule=='center':
            return pixels[:,2:4].copy()
        if rule=='center_x':
            return pixels[:,[2,1]].copy()
        if rule not in ('offset','ridge','ridge_x'):
            raise ValueError('unknown image-only adjustment')
        y=self.offset if rule=='offset' else self.offset+((x-self.mean)/self.spread)@self.coefficients
        corrected=anchor+np.clip(y,-CAP,CAP)*pixels[:,4:]
        if rule=='ridge_x':
            corrected[:,1]=anchor[:,1]
        return corrected

    def export(self):
        return {key:v.tolist() for key,v in vars(self).items()}


def train(batches,exclude):
    """Each seed, then each passage, then each recording has equal weight within its parent."""
    keep=[(seed,start,x,y) for seed,start,x,y in batches if seed!=exclude and len(x)]
    counts=Counter((seed,start) for seed,start,_,_ in keep)
    frequencies=Counter(seed for seed,_ in counts)
    if len(frequencies)<2:
        raise ValueError('insufficient training groups')
    weights=[]
    for seed,start,x,y in keep:
        if len(y)!=len(x):
            raise ValueError('unaligned calibration targets')
        n=len(frequencies)*frequencies[seed]*counts[seed,start]*len(x)
        weights.append(np.full(len(x),1./n))
    w=np.concatenate(weights)
    x=np.concatenate([r[2] for r in keep])
    y=np.concatenate([r[3] for r in keep])
    if not np.isfinite(x).all() or not np.isfinite(y).all() or not np.isclose(w.sum(),1.):
        raise ValueError('invalid training data')
    mean=w@x
    spread=np.sqrt(np.maximum(w@((x-mean)**2),1.e-8))
    z=(x-mean)/spread
    offset=w@y
    coef=np.linalg.solve(z.T@(w[:,None]*z)+np.eye(z.shape[1])*LAMBDA,z.T@(w[:,None]*(y-offset)))
    return Model(mean,spread,offset,coef),(len(frequencies),len(counts),len(keep),len(w))
