"""Independent bounds on one aircraft from two separated, calibrated optical bearings."""
from dataclasses import dataclass
from math import inf,isfinite,radians,tan

import numpy as np


def vector(x):
    a = np.asarray(x,dtype=float)
    if a.shape!=(3,) or not np.isfinite(a).all():
        raise ValueError('expected one finite ENU vector')
    return a


def unit(x):
    a = vector(x)
    length = np.linalg.norm(a)
    if abs(length-1.)>1.e-6:
        raise ValueError('expected a unit bearing')
    return a/length


@dataclass(frozen=True)
class Bearing:
    eye: object
    ray: object
    angle_deg: float
    allowance_m: float = 0.

    def parameters(self):
        if not (0.<=self.angle_deg<45. and 0.<=self.allowance_m<inf):
            raise ValueError('invalid angular or spatial allowance')
        return vector(self.eye),unit(self.ray),tan(radians(self.angle_deg)),self.allowance_m


def axial(a,b):
    """Necessary limits on forward depth in a from the projection of b's cone."""
    x,u,k,e = a
    y,v,h,f = b
    d = x-y
    c = float(u@v)
    lateral = u-c*v
    s = np.linalg.norm(lateral)
    # p = x + t u + q + z, t >= 0, q perpendicular to u, |q| <= kt, |z| <= e.
    # The other observer's nonnegative depth is at most A + B t.
    A,B = float(d@v)+e+f,c+k*s
    lo,hi = 0.,inf
    def require(alpha,beta):
        # alpha * t <= beta. Allow numerical slack, including near parallel rays.
        nonlocal lo,hi
        alpha -= 1.e-13
        beta += 1.e-8
        if alpha>0.:
            hi = min(hi,beta/alpha)
        elif alpha<0.:
            lo = max(lo,beta/alpha)
        elif beta<0.:
            hi = -inf
    require(-B,A)
    # A small collection of support directions yields an outer bound. Never
    # treat nonempty intervals as proof that the two cones actually intersect.
    if s>1.e-10:
        horizontal = lateral/s
    else:
        horizontal = np.eye(3)[np.argmin(abs(v))]
    vertical = np.cross(v,horizontal)
    vertical /= np.linalg.norm(vertical)
    horizontal = np.cross(vertical,v)
    for n in (horizontal,vertical,(horizontal+vertical)/np.sqrt(2.),(horizontal-vertical)/np.sqrt(2.)):
        intercept,slope = float(n@d),float(n@u)
        w = k*np.linalg.norm(n-slope*u)+h*B
        for sign in (1.,-1.):
            require(sign*slope-w,e+f+h*A-sign*intercept)
    return lo,hi


def project(camera,limits,axis):
    """Enclose the projection of the full admissible cone segment, in metres."""
    eye,u,k,e = camera
    lo,hi = limits
    center = float(eye@axis)
    slope = float(u@axis)
    radius = k*np.linalg.norm(axis-slope*u)
    low,high = slope-radius,slope+radius
    return (center+low*(hi if low<0. else lo)-e,
            center+high*(hi if high>0. else lo)+e)


def locate(first,second):
    """Use no reported position, range, speed, guessed identity or aircraft class."""
    a,b = first.parameters(),second.parameters()
    la,lb = axial(a,b),axial(b,a)
    if any(lo>hi for lo,hi in (la,lb)):
        return dict(status='inconsistent')
    axes = [*np.eye(3),a[1]]
    bounds = {}
    for key,n in zip(('east','north','up','forward'),axes,strict=True):
        l1,h1 = project(a,la,n)
        l2,h2 = project(b,lb,n)
        lo,hi = max(l1,l2),min(h1,h2)
        if lo>hi+1.e-7:
            return dict(status='inconsistent')
        bounds[key] = [float(lo-1.e-7) if isfinite(lo) else None,
                       float(hi+1.e-7) if isfinite(hi) else None]
    status = 'bounded' if all(None not in v for v in bounds.values()) else 'unbounded'
    return dict(status=status,forward_enu=a[1].tolist(),projections_m=bounds)


def compare(location,report,allowance_m=0.):
    """Report minus optical, with separate isotropic uncertainty on the report."""
    p = vector(report)
    if not 0.<=allowance_m<inf:
        raise ValueError('invalid report allowance')
    if location['status']=='inconsistent':
        return dict(status='inconsistent')
    out = {}
    for key,(lo,hi) in location['projections_m'].items():
        value = float(p@unit(location['forward_enu'])) if key=='forward' else float(p[('east','north','up').index(key)])
        low = value-hi-allowance_m if hi is not None else None
        high = value-lo+allowance_m if lo is not None else None
        sign = 1 if low is not None and low>0. else -1 if high is not None and high<0. else 0
        out[key] = dict(low_m=low,high_m=high,sign=sign)
    return dict(status=location['status'],components=out)
