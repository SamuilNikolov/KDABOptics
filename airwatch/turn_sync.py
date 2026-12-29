"""Estimate relative exposure time and heading bias from paired bearings alone."""
from dataclasses import dataclass

import numpy as np

from .pair_motion import intersect
from .turn_fit import FPS

MAX_AGE_S=.06
MAX_HEADING_DEG=.05
MIN_ROWS=24
HALF=6


@dataclass(frozen=True)
class Correction:
    n: int
    reason: str
    age_s: float
    heading_deg: float
    proposed_s: float | None=None
    proposed_deg: float | None=None
    age_se_s: float | None=None
    heading_se_deg: float | None=None
    coupling: float | None=None


def unit(x):
    norm=np.linalg.norm(x,axis=-1,keepdims=True)
    return x/np.where(norm>1.e-10,norm,np.nan)


def spin(v,heading_deg):
    """Rotate an ENU bearing clockwise about local up."""
    c,s=np.cos(np.radians(heading_deg)),np.sin(np.radians(heading_deg))
    x,y,z=np.moveaxis(v,-1,0)
    return np.stack((c*x+s*y,c*y-s*x,z),axis=-1)


def equations(eyes,u,v):
    """Per-exposure epipolar constraint linearized in seconds and radians.

    Inputs are one calibration interval from each eye. Drop unsupported
    finite differences rather than bridging a tracking outage.
    """
    u,v=np.asarray(u,float),np.asarray(v,float)
    eyes=np.asarray(eyes,float)
    if (eyes.shape!=(2,3) or not np.isfinite(eyes).all() or np.linalg.norm(eyes[0]-eyes[1])<1.
            or u.ndim!=2 or u.shape!=v.shape or u.shape[1]!=3 or len(u)<=2*HALF):
        raise ValueError('need distinct stations and equal bearing grids')
    for a in (u,v):
        good=np.isfinite(a)
        if (np.isinf(a).any() or (good.any(1)!=good.all(1)).any()
                or np.any(np.abs(np.linalg.norm(a,axis=1)-1.)>1.e-6)):
            raise ValueError('bearings must be unit vectors or fully missing')
    normal=unit(np.cross(eyes[1]-eyes[0],u[HALF:-HALF]))
    now=v[HALF:-HALF]
    delta=(v[2*HALF:]-v[:-2*HALF])*(FPS/(2.*HALF))
    yaw=np.column_stack((now[:,1],-now[:,0],np.zeros(len(now))))
    rows=np.stack([np.sum(normal*col,axis=1) for col in (delta,yaw,-now)],axis=1)
    return rows[np.isfinite(rows).all(1)]


def estimate(rows,joint=True):
    """Return a zero correction when calibration is unsupported or implausible."""
    a=np.asarray(rows,float)
    if a.ndim!=2 or a.shape[1]!=3 or not np.isfinite(a).all():
        raise ValueError('invalid epipolar rows')
    n=len(a)
    if n<MIN_ROWS:
        return Correction(n,'short',0.,0.)
    x,y=a[:,:2 if joint else 1],a[:,2]
    scale=np.linalg.norm(x,axis=0)
    if scale.min()<1.e-8:
        return Correction(n,'rank',0.,0.)
    z=x/scale
    beta,_,rank,_=np.linalg.lstsq(z,y,rcond=1.e-7)
    if rank<x.shape[1]:
        return Correction(n,'rank',0.,0.)
    values=beta/scale
    residual=y-x@values
    var=residual@residual/(n-rank)
    se=np.sqrt(np.diag(np.linalg.inv(z.T@z))*var)/scale
    age=float(values[0])
    angle=float(np.degrees(values[1])) if joint else 0.
    reason='limit' if abs(age)>MAX_AGE_S or abs(angle)>MAX_HEADING_DEG else 'accepted'
    apply=reason=='accepted'
    return Correction(n,reason,age if apply else 0.,angle if apply else 0.,age,angle,
                      float(se[0]),float(np.degrees(se[1])) if joint else None,
                      float(z[:,0]@z[:,1]) if joint else None)


def align(v,age_s,heading_deg):
    """Interpolate B at t+age and rotate into the corrected frame. No extrapolation."""
    v=np.asarray(v,float)
    if (v.ndim!=2 or v.shape[1]!=3 or not len(v) or not abs(age_s)<=MAX_AGE_S
            or not abs(heading_deg)<=MAX_HEADING_DEG):
        raise ValueError('invalid correction')
    shift=age_s*FPS
    left=int(np.floor(shift))
    fraction=shift-left
    index=np.arange(len(v))+left
    if fraction>1.-1.e-10:
        index+=1
        fraction=0.
    use_next=fraction>1.e-10
    inside=(index>=0)&(index+int(use_next)<len(v))
    out=np.full_like(v,np.nan)
    ids=index[inside]
    out[inside]=v[ids] if not use_next else (1.-fraction)*v[ids]+fraction*v[ids+1]
    return spin(unit(out),heading_deg)


def points(eyes,u,v,cal):
    adjusted=align(v,cal.age_s,cal.heading_deg)
    if u.shape!=adjusted.shape:
        raise ValueError('different exposure grids')
    mask=np.isfinite(u).all(1)&np.isfinite(adjusted).all(1)
    xyz=np.full_like(adjusted,np.nan)
    reason=np.ones(len(mask),np.uint8)
    if mask.any():
        hit=intersect(eyes[0],u[mask],eyes[1],adjusted[mask])
        xyz[mask]=np.where(hit.valid[:,None],hit.midpoint,np.nan)
        reason[mask]=np.where(hit.valid,0,2)
    return xyz,reason
