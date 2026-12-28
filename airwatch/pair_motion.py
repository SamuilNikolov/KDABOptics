"""Motion from two calibrated cameras. No mapped strip or radio fixes in inversion."""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Intersection:
    midpoint: np.ndarray
    separation: np.ndarray
    sine: np.ndarray
    valid: np.ndarray


def intersect(a, u, b, v, *, min_angle_deg=1., gap_m=3., gap_slope=.002):
    """Closest points on two forward rays with angle and miss-distance checks.

    Leading dimensions may broadcast, e.g. u[frame,3], v[draw,frame,3].
    The geometric checks cannot prove both cameras tracked the same object.
    """
    a,u,b,v = (np.asarray(q,float) for q in (a,u,b,v))
    if (a.shape!=(3,) or b.shape!=(3,) or u.shape[-1:]!=(3,) or v.shape[-1:]!=(3,)
            or not all(np.isfinite(x).all() for x in (a,u,b,v,min_angle_deg,gap_m,gap_slope))
            or not 0<min_angle_deg<90 or min(gap_m,gap_slope)<0
            or any(np.any(abs(np.linalg.norm(x,axis=-1)-1.)>1.e-6) for x in (u,v))):
        raise ValueError('expected finite camera locations and unit directions')
    u,v = np.broadcast_arrays(u,v)
    delta = b-a
    dot = np.sum(u*v,axis=-1)
    power = np.maximum(0.,1.-dot*dot)
    den = np.maximum(power,1.e-12)
    x,y = u@delta,v@delta
    left,right = (x-dot*y)/den,(dot*x-y)/den
    p,q = a+left[...,None]*u,b+right[...,None]*v
    gap = np.linalg.norm(p-q,axis=-1)
    sine = np.sqrt(power)
    ok = ((sine>=np.sin(np.deg2rad(min_angle_deg))) & (left>0.) & (right>0.)
          & (gap<=np.maximum(gap_m,gap_slope*np.minimum(left,right))))
    return Intersection(np.where(ok[...,None],(p+q)/2,np.nan),gap,sine,ok)


def motion(points, dt, *, radius=12, fraction=.8):
    """Centered quadratic fit. NaN points represent absent observations.

    The first and last radius samples are omitted. Never bridge a missing
    center or use a window supported on only one side. Return position,
    velocity and a mask. Inputs are regularly spaced, with shape [...,N,3].
    """
    points = np.asarray(points,float)
    if (points.ndim<2 or points.shape[-1]!=3 or not 0<dt<np.inf
            or not isinstance(radius,int) or radius<2 or not .5<fraction<=1.
            or points.shape[-2]<2*radius+1):
        raise ValueError('invalid time series or window')
    size = 2*radius+1
    valid = np.isfinite(points).all(axis=-1)
    values = np.where(valid[...,None],points,0.)
    stack = np.lib.stride_tricks.sliding_window_view
    mask = stack(valid,size,axis=-1)
    data = stack(values,size,axis=-2)
    ok = ((mask.sum(-1) >= fraction*size)&mask[...,radius]
          &(mask[...,:radius].sum(-1)>=radius//2)
          &(mask[...,radius+1:].sum(-1)>=radius//2))
    t = np.arange(-radius,radius+1)/radius
    A = np.stack((np.ones_like(t),t,t**2),axis=1)
    gram = (mask @ (A[:,:,None]*A[:,None,:]).reshape(size,9)).reshape(ok.shape+(3,3))
    rhs = (data@A).swapaxes(-1,-2)
    gram[~ok] = np.eye(3)
    coef = np.linalg.solve(gram,rhs)
    coef[~ok] = np.nan
    return coef[...,0,:],coef[...,1,:]/(dt*radius),ok
