"""Fit an approaching aircraft to three wheel centres across multiple frames.

Experimental horizontal pinhole model. Pixel coordinates may have an arbitrary
translation at each time. All ranges and speeds are conditional on a known
lateral offset, aircraft dimensions, constant speed and constant aspect bias.
"""
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares

from .gear_aspect import project

MODES=('locked','yaw','drift','self','free','logged')


@dataclass(frozen=True)
class WheelFit:
    end_s: float
    end_m: float
    speed_mps: float
    aspect_deg: float
    focal_px: np.ndarray
    rms_px: float
    boundary: bool

    def range_at(self,t):
        return self.end_m+(self.end_s-np.asarray(t))*self.speed_mps


def centered(uv):
    return uv-np.mean(uv,axis=0)


def fit(times,measurements,offset,nominal,mode,*,track=7.59,wheelbase=12.64,
        focal_time=None):
    """Ordered left main, right main and nose coordinates as a 3 by N array.

    Nominal focal length is a scalar for all modes except logged, which
    requires the focal length at every exposure. Free mode profiles out a
    separate scale at every time. It uses nominal only for initialization.
    In drift mode, focal_time can place the known focal value at a distinct
    calibration epoch instead of the middle of the observation window.
    """
    t=np.asarray(times,float)
    uv=np.asarray(measurements,float)
    f=np.asarray(nominal,float)
    if (mode not in MODES or t.ndim!=1 or len(t)<6 or np.any(np.diff(t)<=0)
            or np.ptp(t)<2. or uv.shape!=(3,len(t)) or np.any(uv[0]>=uv[1])
            or f.shape!=(t.shape if mode=='logged' else ()) or np.any(f<=0.)
            or not all(np.isfinite(x).all() for x in (t,uv,f,offset,track,wheelbase))
            or min(track,wheelbase)<=0. or offset<10.*max(track,wheelbase)):
        raise ValueError('need a time-ordered approach and usable calibration')
    dt=t[-1]-t
    ramp=1.-2.*dt/dt[0]
    if focal_time is not None:
        if (mode!='drift' or np.ndim(focal_time)!=0 or not np.isfinite(focal_time)
                or np.max(np.abs(t-focal_time))<=0.):
            raise ValueError('need a finite reference time in drift mode')
        ramp=(t-focal_time)/np.max(np.abs(t-focal_time))
    obs=centered(uv)
    # The end depth and forward speed constrain all other frames.
    seed=np.broadcast_to(f,t.shape)*track/(uv[1]-uv[0])
    approx=.5*(seed+np.sqrt(np.maximum(0.,seed**2-4.*offset**2)))
    v,r=np.polyfit(dt,approx,1)
    init=[np.clip(r,offset*1.01,offset*19.),np.clip(v,31.,109.)]
    lower=[offset,30.]
    upper=[20.*offset,110.]
    if mode!='locked':
        init.append(0.)
        lower.append(-3.)
        upper.append(3.)
    if mode in ('drift','self'):
        init.append(0.)
        limit=.1 if focal_time is None else .25
        lower.append(-limit)
        upper.append(limit)
    if mode=='self':
        init.append(1.)
        lower.append(.8)
        upper.append(1.2)

    def residual(params,return_scale=False):
        x=params[0]+params[1]*dt
        bias=params[2] if mode!='locked' else 0.
        unit=centered(np.stack(project(x,offset,track,wheelbase,bias)))
        if mode=='free':
            scale=(obs*unit).sum(0)/(unit*unit).sum(0)
        elif mode in ('drift','self'):
            scale=f*((params[4] if mode=='self' else 1.)+params[3]*ramp)
        else:
            scale=np.broadcast_to(f,t.shape)
        if return_scale:
            return scale
        return (scale*unit-obs).ravel()

    opt=least_squares(residual,init,bounds=(lower,upper),x_scale='jac',max_nfev=200)
    scale=residual(opt.x,True)
    if not opt.success or np.any(scale<=0):
        raise ValueError('unusable optical fit')
    return WheelFit(float(t[-1]),float(opt.x[0]),float(opt.x[1]),
                    float(opt.x[2]) if mode!='locked' else 0.,scale,
                    float(np.sqrt(np.mean(opt.fun**2))),bool(np.any(opt.active_mask)))
