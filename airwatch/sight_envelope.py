"""Conditional transverse magnitudes with no report-directed optical association."""
from dataclasses import dataclass
from math import isfinite

import numpy as np


@dataclass(frozen=True)
class Allowance:
    position_m: float
    clock_s: float
    angle_deg: float = .12
    speed_mps: float = 90.

    def __post_init__(self):
        if not all(isfinite(x) and x>=0. for x in vars(self).values()) or self.angle_deg>90.:
            raise ValueError('invalid allowance')


RULES = dict(synchronized=Allowance(12.,0.),clock=Allowance(12.,.25),
             wide=Allowance(24.,.25),wide_synchronized=Allowance(24.,0.))
MAX_AGE = .065


def limits(points,rays,mask,lag,rules=RULES):
    """points[case,time,3] relative to eye, rays[time,candidate,3], lag[time]."""
    p,u,valid,dt = (np.asarray(x) for x in (points,rays,mask,lag))
    if (p.ndim!=3 or u.ndim!=3 or p.shape[2]!=3 or u.shape[2]!=3
            or valid.dtype!=bool or valid.shape!=u.shape[:2] or dt.shape!=(len(u),)
            or not len(u) or p.shape[1]!=len(u) or not u.shape[1]
            or not np.isfinite(p).all() or not np.isfinite(u).all()
            or not np.isfinite(dt).all() or np.any((dt<0.)|(dt>MAX_AGE+1.e-8))):
        raise ValueError('invalid exposure alignment or dimensions')
    mag = np.linalg.norm(u,axis=-1)
    if np.any(valid&(abs(mag-1.)>1.e-6)):
        raise ValueError('expected unit directions')
    u = u/np.where(valid,mag,1.)[...,None]
    # atan2 avoids subtracting almost equal squared lengths near parallelism.
    vertical = np.linalg.norm(np.cross(p[:,:,None,:],u[None]),axis=-1)
    parallel = np.abs(np.einsum('cti,tki->ctk',p,u))
    angles = np.arctan2(vertical,parallel)
    nearest = np.min(np.where(valid,angles,np.inf),axis=-1)
    farthest = np.max(np.where(valid,angles,-np.inf),axis=-1)
    ok = valid.any(axis=1)
    length = np.linalg.norm(p,axis=-1)
    result = {}
    for name,b in rules.items():
        theta = np.radians(b.angle_deg)
        margin = b.position_m+b.speed_mps*(dt+b.clock_s)
        low = length*np.sin(np.maximum(0.,np.where(ok,nearest,0.)-theta))
        high = length*np.sin(np.minimum(np.pi/2.,np.where(ok,farthest,0.)+theta))
        result[name] = (np.where(ok,np.maximum(low-margin,0.),np.nan),
                        np.where(ok,high+margin,np.nan))
    return result


def triples(t,valid):
    """Report at the third success. Never carry a streak across a gap."""
    t,valid = np.asarray(t),np.asarray(valid)
    if (t.ndim!=1 or valid.ndim<1 or valid.shape[-1]!=len(t) or valid.dtype!=bool
            or not np.isfinite(t).all() or not np.all(np.diff(t)>0.)):
        raise ValueError('invalid report order')
    continuous = abs(np.diff(t)-.2)<=.1000001
    result = np.zeros_like(valid)
    result[...,2:] = (valid[...,2:]&valid[...,1:-1]&valid[...,:-2]
                      &continuous[1:]&continuous[:-1])
    return result


class Monitor:
    """Single report ID, fixed camera. Do not mix this evidence into the identity lock."""
    def __init__(self,assumption):
        if assumption not in RULES:
            raise ValueError('unknown envelope')
        self.name = assumption
        self.last = -np.inf
        self.streak = 0
        self.eye = None

    def push(self,stamp,exposure,point,observations):
        if not self.last<stamp<=exposure or not isfinite(exposure):
            raise ValueError('expected an aligned, increasing timestamp')
        dt = stamp-self.last
        self.last = stamp
        out = dict(assumption=self.name,positive_triple=False,candidates=len(observations))
        if point is None or not observations or exposure-stamp>MAX_AGE+1.e-8:
            self.streak = 0
            return dict(out,status='unavailable')
        eye = tuple(observations[0]['eye_enu'])
        if len(eye)!=3 or any(tuple(o['eye_enu'])!=eye for o in observations):
            raise ValueError('shared camera center required')
        if self.eye!=eye or abs(dt-.2)>.1000001:
            self.streak = 0
        self.eye = eye
        p = np.asarray(point,float)
        if p.shape!=(3,):
            raise ValueError('invalid position')
        rays = np.asarray([o['ray_enu'] for o in observations],float)
        profile = {self.name:RULES[self.name]}
        low,high = limits((p-eye)[None,None],rays[None],np.ones((1,len(rays)),bool),
                          [exposure-stamp],profile)[self.name]
        lo,hi = float(low[0,0]),float(high[0,0])
        self.streak = min(3,self.streak+1) if lo>0. else 0
        out.update(status='conditional_on_target_visible',transverse_m=[lo,hi],
                   positive_triple=self.streak==3)
        return out
