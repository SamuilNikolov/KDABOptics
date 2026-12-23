"""Evaluate whether an optical jump resembles scaling of a previous measurement error."""
import numpy as np

from .adaptive_contrast import predict
from .angle_floor import decisions
from .dose_grid import norm
from .joint_change import SPLIT,WINDOW

LIMITS = dict(original=(False,0.),fixed12=(False,12.),fixed15=(False,15.),
              guard8=(True,8.),guard10=(True,10.),guard12=(True,12.))
BRANCHES = ('none','strict5','cautious14')
METHODS = tuple((k+'_'+b) for k in LIMITS for b in BRANCHES)


def unexplained(delta,prior):
    denominator = np.sum(prior*prior,axis=-1)
    a = np.sum(delta*prior,axis=-1)/np.where(denominator>0.,denominator,1.)
    return norm(delta-np.clip(a,-.5,1.)[...,None]*prior)


def jump_filter(rays,points,observed):
    origin = observed['origin']['joint5']
    has = origin>=0
    keep = {k:np.zeros_like(has) for k in LIMITS}
    if not has.any():
        return keep
    ids,j = np.nonzero(has)
    split = origin[ids,j]
    if np.any(split<SPLIT) or np.any(j-split<WINDOW-SPLIT-1):
        raise ValueError('unavailable jump')
    indices = split[:,None]+np.arange(-SPLIT,0)
    u = rays[indices]
    h = np.cross(u,[0.,0.,1.])
    h /= norm(h)[:,:,None]
    p = points[ids[:,None],indices]
    prior = np.stack([np.sum(p*v,axis=2).mean(axis=1) for v in (h,np.cross(h,u))],axis=1)
    change = observed['changes']['optical'][ids,split-SPLIT]
    raw,adjusted = norm(change),unexplained(change,prior)
    for k,(guard,limit) in LIMITS.items():
        keep[k][ids,j] = (adjusted if guard else raw)>=limit
    return keep


def compare(stamps,rays,points):
    obs,base = decisions(stamps,rays,points)
    keep = jump_filter(rays,points,obs)
    block,ready,flags = predict(stamps,rays,points)
    level = base['angle60']['level']
    if not np.array_equal(level|keep['original'],base['angle60']['active']):
        raise ValueError('lost original evidence')
    return obs,level,keep,block,ready,{k:(np.zeros_like(level) if k=='none' else flags[k]) for k in BRANCHES}
