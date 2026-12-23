"""Reconsider only the signed estimate of an already released change."""
import numpy as np

from . import onset_refit as linked

METHODS = ('linked','after','steady','replacement','mixture')


def covariance(t,step):
    d = abs(t[:,:,None]-t[:,None,:])/.2
    ar = .9**d
    scale = 3.+3.*step
    transition = ar*(scale[:,:,None]*scale[:,None,:])
    independent = transition*(step[:,:,None]==step[:,None,:])
    steady = 9.*ar
    fast = 9.*.4**d
    # A shared uncertain intercept contributes a constant 4 m² to every entry.
    return dict(steady=steady+4.,replacement=independent+4.,
                mixture=.25*(steady+fast+transition+independent)+4.)


def weights(t,split):
    t = np.asarray(t,float)
    split = np.asarray(split)
    if (t.ndim!=2 or not 1<=len(t)<=256 or t.shape[1]!=linked.LENGTH
            or split.shape!=(len(t),) or not np.isfinite(t).all() or not np.isfinite(split).all()
            or np.any(abs(np.diff(t,axis=1)-.2)>.1000001)):
        raise ValueError('expected contiguous fixed-length histories')
    if np.any((t[:,linked.SPLITS]==split[:,None]).sum(axis=1)!=1):
        raise ValueError('split must be a candidate timestamp in the history')
    step = (t>=split[:,None]).astype(float)
    out = dict(after=step/step.sum(axis=1,keepdims=True))
    for name,matrix in covariance(t,step).items():
        z = np.linalg.solve(matrix,step[...,None])[...,0]
        out[name] = z/np.sum(z*step,axis=1,keepdims=True)
    return out


def estimate(stamps,rays,points):
    t,u,p = linked.validate(stamps,rays,points)
    ref = linked.estimate(t,u,p)['linked']
    right = np.cross(u,[0.,0.,1.])
    right /= np.linalg.norm(right,axis=-1,keepdims=True)
    basis = np.stack([right,np.cross(right,u)],axis=2)
    y = np.einsum('bnjk,bnk->bnj',basis,p)
    result = dict(linked=ref['value'])
    for method,w in weights(t,ref['when']).items():
        result[method] = np.einsum('bn,bnk->bk',w,y)
    return result,ref['when']
