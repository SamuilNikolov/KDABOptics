"""Conditional runway range from three wheel groups during a panning pass.

Horizontal pinhole model. All three groups must be visible and their
horizontal coordinates measured at the same exposure. Metres and pixels.
"""
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class GearGeometry:
    forward_m: np.ndarray
    effective_f_px: np.ndarray
    valid: np.ndarray


def project(x,offset,track,wheelbase,aspect_bias_deg):
    """Unit-focal projection with increasing image x toward the nearer main wheel.

    Positive bias rotates the nose away from the observer's line to the
    main gear, increasing the magnitude of its image displacement.
    """
    dist=np.hypot(x,offset)
    angle=np.arctan2(offset,x)+np.deg2rad(aspect_bias_deg)
    c,s=np.cos(angle),np.sin(angle)
    a=track/2.
    return (-a*c/(dist+a*s),a*c/(dist-a*s),-wheelbase*s/(dist-wheelbase*c))


def aspect_range(left,right,nose,*,offset,track,wheelbase,aspect_bias_deg=0.):
    """Invert a common-exposure ratio with no focal-length input.

    Assumes locally centered panning, level gear and a known lateral
    offset. Restricted to a head-on approach with small bias. Range
    outside [offset,40*offset] is explicitly withheld.
    """
    values=(offset,track,wheelbase,aspect_bias_deg)
    if (not all(np.ndim(x)==0 and np.isfinite(x) for x in values)
            or min(track,wheelbase)<=0 or offset<10*max(track,wheelbase)
            or abs(aspect_bias_deg)>3.):
        raise ValueError('unsupported pass geometry')
    a,b,n=np.broadcast_arrays(*[np.asarray(x,float) for x in (left,right,nose)])
    ok=np.isfinite(a)&np.isfinite(b)&np.isfinite(n)&(b>a)
    span=np.where(ok,b-a,1.)
    measured=(.5*(a+b)-n)/span
    lo=np.full_like(span,offset)
    hi=40.*lo
    def ratio(x):
        left,right,front=project(x,*values)
        return (.5*(left+right)-front)/(right-left)
    ok=ok&(measured<=ratio(lo)+1.e-12)&(measured>=ratio(hi)-1.e-12)
    for _ in range(44):
        mid=.5*(lo+hi)
        increase=ratio(mid)>measured
        lo=np.where(increase,mid,lo)
        hi=np.where(increase,hi,mid)
    x=.5*(lo+hi)
    left,right,_=project(x,*values)
    return GearGeometry(np.where(ok,x,np.nan),np.where(ok,span/(right-left),np.nan),ok)


def straight_fit(t,geometry):
    """Average positive approach speed, intercept of range and scatter."""
    t=np.asarray(t,float)
    x=geometry.forward_m
    if (t.ndim!=1 or x.shape!=t.shape or not np.isfinite(t).all()
            or np.any(np.diff(t)<=0) or np.count_nonzero(geometry.valid)<3):
        raise ValueError('need three or more ordered measurements')
    t,x=t[geometry.valid],x[geometry.valid]
    slope,base=np.polyfit(t,x,1)
    rms=np.sqrt(np.mean((x-base-slope*t)**2))
    return -float(slope),float(base),float(rms)
