"""Experimental motion from a calibrated bearing track over a straight strip.

A single ray cannot prove occupancy. The caller must independently justify
motion along one candidate centreline. No reports or labels enter this fit.
"""
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class Strip:
    origin: np.ndarray
    axis: np.ndarray
    right: np.ndarray


@dataclass(frozen=True)
class Motion:
    strip: Strip
    times: np.ndarray
    station: np.ndarray
    speed: np.ndarray
    up: np.ndarray
    sine: np.ndarray
    support: np.ndarray
    valid: np.ndarray
    # Inclusive-exclusive source indices for auditing camera timestamps.
    spans: np.ndarray


def strip(origin, forward):
    p, a = np.asarray(origin, float), np.asarray(forward, float)
    if (p.shape != (2,) or a.shape != (2,) or not np.isfinite([p,a]).all()
            or np.linalg.norm(a) < 1.e-6):
        raise ValueError('expected finite horizontal origin and direction')
    a = a / np.linalg.norm(a)
    return Strip(p, a, np.array([a[1], -a[0]]))


def project(eye, rays, plane):
    """Intersect rays with a vertical plane. Return invalid behind the eye."""
    den = rays[:,:2] @ plane.right
    width = (plane.origin-eye[:2]) @ plane.right
    r = width / np.where(abs(den) > 1.e-8, den, np.nan)
    ok = (r > 0.) & np.isfinite(r) & (abs(den) >= .08)
    return (eye + r[:,None]*rays), abs(den), ok


def local_fit(t, values):
    """Quadratic about zero with a single robust reweighting of outliers."""
    basis = np.stack((np.ones_like(t),t,t*t),axis=1)
    coeff = np.linalg.lstsq(basis,values,rcond=None)[0]
    delta = abs(values-basis@coeff)
    scale = np.maximum(.02, 2.5*np.median(delta,axis=0))
    weight = np.minimum(1., scale/np.maximum(delta,1.e-9))
    return np.stack([np.linalg.lstsq(basis*w[:,None],v*w,rcond=None)[0]
                     for v,w in zip(values.T,weight.T,strict=True)],axis=1)


def estimate(t, rays, eye, strips, queries, *, hz=30., radius=1.25):
    """Centered exposure fit. Requires lookahead and a 0–6 s track prefix.

    Return None if the first six seconds do not pick one forward-facing
    plane. The lateral coordinate is assumed zero. Up uses local ENU.
    """
    t,rays,eye,queries = map(lambda v:np.asarray(v,float),(t,rays,eye,queries))
    if (t.ndim!=1 or queries.ndim!=1 or rays.shape!=(len(t),3) or eye.shape!=(3,)
            or not all(np.isfinite(v).all() for v in (t,rays,eye,queries,hz,radius))
            or np.any(np.diff(t)<=0) or np.any(abs(np.linalg.norm(rays,axis=1)-1.)>1.e-5)
            or hz<=0 or radius<=0):
        raise ValueError('invalid exposure sequence, unit rays or fit parameters')
    prefix = (t>=0.) & (t<6.)
    if prefix.sum() < 3*hz:
        return None
    choices = []
    for plane in strips:
        p, sine, good = project(eye,rays,plane)
        if good[prefix].mean() >= .90:
            choices.append((plane,p,sine,good))
    if len(choices)!=1:
        return None
    plane,p,sine,good = choices[0]
    coords = np.stack(((p[:,:2]-plane.origin)@plane.axis,p[:,2]),axis=1)
    spans = np.column_stack((np.searchsorted(t,queries-radius),
                             np.searchsorted(t,queries+radius,side='right')))
    values = np.full((len(queries),5),np.nan)
    for i,(lo,hi) in enumerate(spans):
        mask = good[lo:hi]
        dt = t[lo:hi][mask]-queries[i]
        support = min(1.,len(dt)/(2*radius*hz))
        if (support < .55 or len(dt)<8 or dt[0]>-.65*radius or dt[-1]<.65*radius
                or np.min(abs(dt))>.15):
            continue
        coeff = local_fit(dt,coords[lo:hi][mask])
        values[i] = (coeff[0,0],coeff[1,0],coeff[0,1],
                     np.median(sine[lo:hi][mask]),support)
    return Motion(plane,queries,*values.T,np.all(np.isfinite(values),axis=1),spans)


def closure(motion, span=5.):
    """Can the image motion close a five-second trapezoid?

    For constant acceleration, displacement equals elapsed time times
    the average endpoint speed. Drift, jerk and weak geometry can all
    break this check. A small value cannot prove centreline occupancy.
    """
    t = motion.times
    if (len(t)<2 or not np.isfinite(span) or span<=0 or np.any(np.diff(t)<=0)
            or not np.allclose(np.diff(t),t[1]-t[0])):
        raise ValueError('closure needs uniformly spaced motion estimates')
    k = int(round(span/(t[1]-t[0])))
    if k<=0 or k>=len(t) or not np.isclose(t[k]-t[0],span):
        raise ValueError('unsupported closure span')
    ok = motion.valid[k:] & motion.valid[:-k]
    if ok.sum()<5 or ok.mean()<.60:
        return None
    delta = motion.station[k:]-motion.station[:-k]
    expected = .5*span*(motion.speed[k:]+motion.speed[:-k])
    return float(np.percentile(abs(delta[ok]-expected[ok]),85))


def compare(station,speed,t,eligible):
    """Report minus image. Correct the clock from a separate early window.

    Arrays end in the report axis. Positive implies ahead. Lag in seconds is
    clipped to the assumed clock search range, separate from hidden age.
    """
    import warnings
    delta,vel,t,ok = np.broadcast_arrays(station,speed,t,eligible)
    safe = ok & np.isfinite(delta) & np.isfinite(vel) & (vel>=8.)
    before = safe & (t>=1.3) & (t<6.7)
    after = safe & (t>=9.3) & (t<14.7)
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore',message='All-NaN slice encountered',category=RuntimeWarning)
        lag = np.nanmedian(np.where(before,delta/np.maximum(vel,8.),np.nan),axis=-1)
        lag = np.clip(lag,-.5,.5)
        raw = np.nanmedian(np.where(after,delta,np.nan),axis=-1)
        adjusted = np.nanmedian(np.where(after,delta-lag[...,None]*vel,np.nan),axis=-1)
    post = after.sum(axis=-1)>=3
    return (np.where(post,raw,np.nan),
            np.where(post & (before.sum(axis=-1)>=3),adjusted,np.nan))
