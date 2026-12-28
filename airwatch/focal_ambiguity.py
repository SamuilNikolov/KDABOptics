"""Alternative approach paths with the same predicted main-wheel widths.

The reference path is an optical straight-line fit. Do not supply radio
positions to choose the alternative. All input times share one video clock.
"""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Path:
    distance_m: np.ndarray
    focal_px: np.ndarray
    speed_mps: np.ndarray
    acceleration_mps2: np.ndarray


def width(distance,offset,focal,track):
    """Weak perspective on the far branch, with no aircraft crab angle."""
    x,f=np.broadcast_arrays(np.asarray(distance,float),np.asarray(focal,float))
    if (not np.isfinite([offset,track]).all() or min(offset,track)<=0.
            or not np.isfinite(x).all() or not np.isfinite(f).all()
            or np.any(x<=offset) or np.any(f<=0.)):
        raise ValueError('need positive geometry on the far branch')
    return f*track*x/(x*x+offset*offset)


def alternate(t,first_distance,speed,offset,focal,probe,shift):
    """Change station at probe and return smoothly to the baseline by the last frame.

    Distance decreases with positive speed. The correction and its first two
    derivatives vanish at the final exposure. The probe is confined to the
    first 60% of the segment to avoid near-singular endpoint normalization.
    """
    t=np.asarray(t,float)
    if (t.ndim!=1 or len(t)<2 or not np.isfinite(t).all() or np.any(np.diff(t)<=0.)
            or not np.isfinite([first_distance,speed,offset,focal,probe,shift]).all()
            or min(speed,offset,focal)<=0.):
        raise ValueError('expected ordered timestamps and positive camera scale and speed')
    duration=t[-1]-t[0]
    phase=(probe-t[0])/duration
    if not 0.<=phase<=.60:
        raise ValueError('probe outside the first 60 percent of the segment')
    def shape(u):
        return (1.-u)**3*(1.+3.*u+6.*u*u)
    u=(t-t[0])/duration
    amplitude=shift/shape(phase)
    x=first_distance-speed*(t-t[0])
    y=x-amplitude*shape(u)
    # A continuous check independent of the number of observed frames.
    if speed<=max(0.,1.875*amplitude/duration):
        raise ValueError('alternative would stop or reverse')
    slope=-30.*u*u*(1.-u)**2/duration
    curvature=-60.*u*(1.-u)*(1.-2.*u)/(duration**2)
    f=width(x,offset,focal,1.)/width(y,offset,1.,1.)
    return Path(y,f,speed+amplitude*slope,amplitude*curvature)


def sensitivity(t,station,camera_station,speed,offset,focal,track,probe,shifts,span):
    """Summarize one optical fit. Station is the fitted value at the first observation."""
    t,span=np.asarray(t,float),np.asarray(span,float)
    if (t.ndim!=1 or len(t)<3 or span.shape!=t.shape or np.any(span<=0.)
            or not np.isfinite(span).all() or not np.isfinite([station,camera_station]).all()):
        raise ValueError('need one positive observed width per timestamp')
    grid=np.unique(np.append(t,probe))
    observed=np.searchsorted(grid,t)
    i=np.searchsorted(grid,probe)
    start=camera_station-station
    baseline=alternate(t,start,speed,offset,focal,probe,0.)
    before=width(baseline.distance_m,offset,focal,track)
    for shift in shifts:
        # Evaluate at the exact probe even when it falls between frames.
        alt=alternate(grid,start,speed,offset,focal,probe,shift)
        after=width(alt.distance_m,offset,alt.focal_px,track)[observed]
        if not np.allclose(before,after,rtol=1.e-12,atol=1.e-9):
            raise ArithmeticError('observational equivalence failed')
        pct=100.*(alt.focal_px/focal-1.)
        yield dict(shift_m=shift,frames=len(t),
                   max_focal_pct=round(float(np.max(np.abs(pct))),4),
                   max_focal_rate_pct_s=round(float(np.max(np.abs(np.diff(pct)/np.diff(grid)))),4),
                   probe_speed_mps=round(float(alt.speed_mps[i]),4),
                   max_speed_change_mps=round(float(np.max(np.abs(alt.speed_mps-speed))),4),
                   max_accel_mps2=round(float(np.max(np.abs(alt.acceleration_mps2))),4),
                   max_span_change_px=round(float(np.max(np.abs(after-before))),9),
                   rms_span_residual_px=round(float(np.mean((after-span)**2)**.5),6))


def nose_checks(distance,offset,track,wheelbase,left,right,nose,split):
    """Fit one constant aspect bias to early marks and test later nose offsets.

    The main-wheel separation sets local image scale. This checks a new
    landmark, without fitting a new path or a new focal history.
    """
    from scipy.optimize import minimize_scalar
    from .gear_aspect import project

    y,l,r,n=(np.asarray(z,float) for z in (distance,left,right,nose))
    if (y.ndim!=1 or type(split)!=int or not 4<=split<=len(y)-3
            or any(z.shape!=y.shape or not np.isfinite(z).all() for z in (y,l,r,n))
            or not np.isfinite([offset,track,wheelbase]).all()
            or min(track,wheelbase)<=0. or offset<10.*max(track,wheelbase)
            or np.any(y<=offset) or np.any(l>=r)):
        raise ValueError('invalid marks or insufficient train and check observations')

    def error(angle):
        a,b,front=project(y,offset,track,wheelbase,angle)
        prediction=(r-l)*(.5*(a+b)-front)/(b-a)
        return .5*(l+r)-n-prediction

    fit=minimize_scalar(lambda angle:np.mean(error(angle)[:split]**2),
                        bounds=(-3.,3.),method='bounded')
    if not fit.success or abs(fit.x)>=2.999:
        raise ValueError('unable to resolve one small aspect offset')
    def rms(x):
        return round(float(np.mean(x*x)**.5),4)
    aligned=error(0.)
    residual=error(fit.x)
    return dict(train=split,checks=len(y)-split,bias_deg=round(float(fit.x),4),
                aligned_train_px=rms(aligned[:split]),fit_train_px=rms(residual[:split]),
                aligned_check_px=rms(aligned[split:]),fit_check_px=rms(residual[split:]))
