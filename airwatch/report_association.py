"""Attribute one 1 Hz report stream to independent stereo candidates.

Each trial has ten report opportunities and a fixed set of local optical IDs.
Only the first five positions can initialize a lock. No type labels or
simulation identities enter either assignment or timing estimation.
"""
from dataclasses import dataclass

import numpy as np

from .age_provenance import compare

METHODS=('locked','nearest','radius','motion','continuity')


@dataclass(frozen=True)
class Link:
    opening: np.ndarray
    late: np.ndarray
    used: np.ndarray
    evidence: object


def winner(votes):
    """Three single-candidate votes in five slots form a strict majority."""
    if votes.dtype.kind!='b' or votes.ndim!=3 or votes.shape[1]!=5 or votes.shape[2]<1:
        raise ValueError('expected five slots and at least one candidate column')
    if (votes.sum(axis=2)>1).any():
        raise ValueError('ambiguous per-slot vote')
    counts=votes.sum(axis=1)
    return np.where(counts.max(axis=1)>=3,counts.argmax(axis=1),-1)


def closest(distance,radius=np.inf,margin=10.):
    """Exclude ties and near-ties even if only one lies inside the radius."""
    valid=np.isfinite(distance)
    d=np.where(valid,distance,np.inf)
    first=np.min(d,axis=-1,keepdims=True)
    contenders=valid&(d<=first+margin)
    return contenders&(contenders.sum(axis=-1,keepdims=True)==1)&(d<=radius)


def match(optical,point,velocity,received,method):
    """Return a mask of the candidates supporting the early and late choices."""
    if method not in METHODS:
        raise ValueError('unknown association rule')
    x,p,v,keep=map(np.asarray,(optical,point,velocity,received))
    if (x.ndim!=5 or x.shape[1]!=10 or x.shape[2]<1 or x.shape[3:]!=(2,3)
            or p.shape!=x.shape[:2]+(3,) or v.shape!=p.shape or keep.shape!=x.shape[:2]
            or keep.dtype.kind!='b' or not np.isfinite(p[keep]).all()):
        raise ValueError('check optical candidates and received positions')
    ids=np.arange(x.shape[2])
    present=np.isfinite(x).all(axis=(-1,-2))&keep[:,:,None]
    diff=p[:,:,None,:]-x[:,:,:,0]
    distance=np.where(present,np.linalg.norm(diff,axis=-1),np.inf)
    initial=closest(distance[:,:5],80.)
    first=winner(initial)
    selected=initial&(ids==first[:,None,None])
    if method=='locked':
        votes=present[:,5:]&(ids==first[:,None,None])
    elif method in ('nearest','radius'):
        votes=closest(distance[:,5:],100. if method=='radius' else np.inf)
    else:
        # Orthogonal separation is independent of any discrepancy along
        # the reported course when the reported direction is accurate.
        motion=v[:,5:,:2]
        speed=np.linalg.norm(motion,axis=-1)
        unit=motion/np.maximum(speed[:,:,None],1.e-8)
        gap=diff[:,5:]
        cross=gap[...,0]*unit[:,:,None,1]-gap[...,1]*unit[:,:,None,0]
        transverse=np.hypot(cross,gap[...,2])
        mismatch=np.linalg.norm(x[:,5:,:,1,:2]-motion[:,:,None],axis=-1)
        candidates=present[:,5:]&(speed[:,:,None]>=8.)&(transverse<=30.)&(mismatch<=12.)
        unique=candidates.sum(axis=2,keepdims=True)==1
        if method=='continuity':
            # Keep the original only if still compatible. Never substitute
            # a new ID when the original disappears under this rule.
            votes=candidates&(ids==first[:,None,None])
        else:
            votes=candidates&unique
    last=np.where(first>=0,winner(votes),-1)
    late=votes&(ids==last[:,None,None])
    return first,last,np.concatenate([selected,late],axis=1)


def infer(optical,point,velocity,t,received,along,method,tags,*,timing='shared'):
    """Estimate station discrepancy on the winning observations only."""
    along=np.asarray(along,float)
    t=np.asarray(t,float)
    if (along.shape!=(3,) or not np.isclose(np.linalg.norm(along),1.) or
            t.shape!=np.shape(received) or not np.all((t[:,:5]>=1.3)&(t[:,:5]<6.7)
            &(t[:,5:]>=9.3)&(t[:,5:]<14.7))):
        raise ValueError('need a unit axis and two disjoint five-sample windows')
    first,last,used=match(optical,point,velocity,received,method)
    chosen=np.where(used[...,None,None],optical,0.).sum(axis=2)
    speed=chosen[:,:,1]@along
    delta=(point-chosen[:,:,0])@along
    evidence=compare(delta,speed,t,used.any(axis=-1),tags,mode=timing)
    return Link(first,last,used,evidence)
