"""Conditional slant distance and height from all measured directions above mapped runway strips."""
from dataclasses import dataclass

import numpy as np

from sitegeo import runways
from .sight_envelope import MAX_AGE,triples

ANGLE = .12
SPEED = 90.
VERTICAL = 15.
WIDTHS = (3,10,25,45)
CHANNELS = ('range','up')
RULES = {'sync':(12.,0.),'clock':(12.,.25),'wide':(24.,.25)}


@dataclass(frozen=True)
class Bounds:
    lower: np.ndarray
    upper: np.ndarray
    count: np.ndarray


def coordinates():
    """The geometry uses only horizontal map coordinates. No elevation model or plane height."""
    start,axes,extent = [],[],[]
    for o,a,length in runways.values():
        u = np.asarray(a[:2],float)
        u = u/np.linalg.norm(u)
        start.append(o[:2])
        axes.append([u,[u[1],-u[0]]])
        extent.append(length)
    return np.array(start),np.array(axes),np.array(extent)


def solve(eye,rays,mask,widths=WIDTHS,angle=ANGLE):
    """Return conservative interval hulls [width,frame,channel]. Camera inputs only."""
    x,u,ok,w = map(np.asarray,(eye,rays,mask,widths))
    if (x.shape!=(3,) or u.ndim!=3 or u.shape[-1]!=3 or not min(u.shape)
            or ok.dtype!=bool or ok.shape!=u.shape[:2] or w.ndim!=1 or not len(w)
            or np.any(w<0.) or not 0.<=angle<45.
            or not all(np.isfinite(v).all() for v in (x,u,w))):
        raise ValueError('invalid camera or corridor')
    norm = np.linalg.norm(u,axis=2)
    if np.any(ok&(abs(norm-1.)>1.e-6)):
        raise ValueError('expected unit rays')
    u = u/np.where(ok,norm,1.)[...,None]
    origins,axes,lengths = coordinates()
    offset = np.einsum('rai,ri->ra',axes,x[:2]-origins)
    rate = np.einsum('rai,tki->tkra',axes,u[:,:,:2])
    delta = 2.*np.sin(np.radians(angle)*.5)
    # True r lies inside a disk of radius delta*r around the measured point.
    # A forward station in [0,L] and offset in [-w,w] yield four half lines a*r<=b.
    shape = (len(w),*ok.shape,len(lengths))
    valid = np.broadcast_to(ok[None,:,:,None],shape).copy()
    low,high = np.zeros(shape),np.full(shape,np.inf)
    for axis,(left,right) in enumerate(((0.,lengths),(-w[:,None,None,None],w[:,None,None,None]))):
        a,h = rate[...,axis],offset[...,axis]
        for coef,limit in ((a-delta,right-h),(-a-delta,h-left)):
            ratio = np.divide(limit,coef,out=np.zeros(shape),where=coef!=0.)
            low = np.maximum(low,np.where(coef<0.,ratio,0.))
            high = np.minimum(high,np.where(coef>0.,ratio,np.inf))
            valid &= (coef!=0.)|(limit>=0.)
    valid &= low<=high
    # Refuse an unbounded surviving direction. Dropping it could invent a sign.
    bounded = (~valid|np.isfinite(high)).all(axis=(2,3))
    z = u[None,:,:,None,2]
    end = np.where(valid&np.isfinite(high),high,0.)
    bottom = x[2]+np.minimum((z-delta)*low,(z-delta)*end)
    top = x[2]+np.maximum((z+delta)*low,(z+delta)*end)
    count = np.where(bounded,valid.sum(axis=(2,3)),0)
    lower = np.stack([np.min(np.where(valid,v,np.inf),axis=(2,3)) for v in (low,bottom)],axis=-1)
    upper = np.stack([np.max(np.where(valid,v,-np.inf),axis=(2,3)) for v in (high,top)],axis=-1)
    return Bounds(np.where(count[...,None],lower,np.nan),np.where(count[...,None],upper,np.nan),count)


def components(points,eye):
    p = np.asarray(points,float)
    if p.shape[-1:]!=(3,) or not np.isfinite(p).all():
        raise ValueError('expected ENU points')
    return np.stack([np.linalg.norm(p-eye,axis=-1),p[...,2]],axis=-1)


def compare(bounds,points,eye,lag,rule):
    """Return reported minus optical intervals [case,width,frame,channel]."""
    lag = np.asarray(lag,float)
    report = components(points,eye)
    if (report.ndim!=3 or report.shape[1:]!=bounds.lower.shape[1:] or lag.shape!=(report.shape[1],)
            or np.any((lag<0.)|(lag>MAX_AGE)) or not np.isfinite(lag).all() or rule not in RULES):
        raise ValueError('invalid report alignment')
    noise,clock = RULES[rule]
    margin = noise+(lag[:,None]+clock)*np.array([SPEED,VERTICAL])
    return report[:,None]-bounds.upper-margin,report[:,None]-bounds.lower+margin


def first_signed(t,lo,hi):
    if lo.shape!=hi.shape or lo.shape[-2:]!=(len(t),2) or np.any(lo>hi):
        raise ValueError('invalid bounds')
    positive,negative = (triples(t,np.moveaxis(a,-2,-1)) for a in (lo>0.,hi<0.))
    hit = positive|negative
    return np.where(hit.any(axis=-1),hit.argmax(axis=-1),-1)
