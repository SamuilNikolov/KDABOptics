"""Compare motion transverse to one sightline, without differentiating noisy range estimates."""
from collections import deque
import math

import numpy as np

from .geometry import unit

WINDOWS = (.4,1.,2.)


def plane(ray):
    right = unit(np.cross(ray,[0.,0.,1.]))
    if np.linalg.norm(right)<.99:
        return None
    return np.stack([right,np.cross(right,ray)])


def fit(history,t,window):
    """Robust tangent velocity from camera samples around an earlier report time.

    Returns only angular motion. No report position, range, velocity, injected
    change, type or ground-truth correspondence enters this estimator.
    """
    if not math.isfinite(t) or window not in WINDOWS:
        raise ValueError('unknown window or timestamp')
    half = window/2
    samples = [(s,o) for s,o in history if abs(s-t)<=half+1.e-7]
    if len(samples)<8 or samples[0][0]>t-.8*half or samples[-1][0]<t+.8*half:
        return dict(status='insufficient_history')
    times = np.array([s for s,o in samples])
    dt = np.diff(times)
    if not np.isfinite(times).all() or np.any(dt<=0):
        raise ValueError('expected increasing exposures')
    if np.max(dt)>.15 or len({o['track'] for _,o in samples})!=1:
        return dict(status='broken_track')
    eyes = np.asarray([o['eye_enu'] for _,o in samples])
    rays = np.asarray([o['ray_enu'] for _,o in samples])
    if (eyes.shape!=(len(samples),3) or rays.shape!=eyes.shape or not np.isfinite(eyes).all()
            or not np.isfinite(rays).all() or np.any(abs(np.linalg.norm(rays,axis=1)-1.)>1.e-6)):
        raise ValueError('invalid optical geometry')
    if np.max(np.linalg.norm(eyes-eyes[0],axis=1))>.01:
        return dict(status='moving_origin')
    u = (times-t)/half
    x = np.column_stack([np.ones_like(u),u,u*u])
    weights = np.ones(len(u))
    for iteration in range(4):
        coeff = np.linalg.lstsq(x*weights[:,None],rays*weights[:,None],rcond=None)[0]
        residual = np.linalg.norm(rays-x@coeff,axis=1)
        scatter = float(np.median(residual))
        if iteration<3:
            weights = np.sqrt(np.minimum(1.,max(1.e-6,1.8*scatter)/np.maximum(1.e-10,residual)))
    if np.linalg.norm(coeff[0])<.99:
        return dict(status='unstable_bearing')
    ray = unit(coeff[0])
    tangent = plane(ray)
    if tangent is None:
        return dict(status='zenith')
    # Derivative of the normalized fitted ray projected onto the tangent basis.
    angular = tangent@coeff[1]/(half*np.linalg.norm(coeff[0]))
    return dict(status='estimated',t=t,window_s=window,track=samples[0][1]['track'],
                eye_enu=eyes[0].tolist(),ray_enu=ray.tolist(),rate_rad_s=angular.tolist(),
                scatter_mrad=scatter*1000.,count=len(samples),
                first_s=float(times[0]),last_s=float(times[-1]))


def compare(rate,position,velocity,visual_range_m=None):
    """Report minus camera angular velocity. Never infer speed along the optical ray."""
    if rate['status']!='estimated':
        return dict(status=rate['status'])
    p = np.asarray(position,float)-rate['eye_enu']
    v = np.asarray(velocity,float)
    if p.shape!=(3,) or v.shape!=(3,) or not np.isfinite(p).all() or not np.isfinite(v).all():
        raise ValueError('invalid report position or ENU velocity')
    ray = np.asarray(rate['ray_enu'])
    distance = float(np.linalg.norm(p))
    if distance<1. or ray@p<=0:
        return dict(status='outside_geometry')
    b = plane(ray)
    sight = p/distance
    reported = b@(v-sight*(sight@v))/distance
    optical = np.asarray(rate['rate_rad_s'])
    delta = reported-optical
    out = dict(status='estimated',reported_range_m=distance,rate_delta_mrad_s=(1000.*delta).tolist(),
               at_report_range_mps=(distance*delta).tolist(),norm_mps=float(distance*np.linalg.norm(delta)))
    if visual_range_m is not None:
        if not 0<visual_range_m<math.inf:
            raise ValueError('invalid independent range')
        # Compare velocity components in the measured plane using an optical scale.
        out['span_delta_mps'] = (b@v-visual_range_m*optical).tolist()
    return out


class RayHistory:
    """Keep short independent visual tracks. A fixed-lag estimate explicitly waits for data."""
    def __init__(self):
        self.tracks = {}
        self.last = -math.inf

    def step(self,t,observations):
        if not math.isfinite(t) or t<=self.last:
            raise ValueError('non-increasing exposure')
        if len({o['track'] for o in observations})!=len(observations):
            raise ValueError('duplicate track')
        self.last = t
        self.tracks = {k:v for k,v in self.tracks.items() if t-v[-1][0]<=.15}
        for o in observations:
            q = self.tracks.setdefault(o['track'],deque(maxlen=512))
            q.append((t,o))
            while t-q[0][0]>max(WINDOWS)+.25:
                q.popleft()

    def at(self,key,t,window):
        if window not in WINDOWS or not math.isfinite(t):
            raise ValueError('unknown window or timestamp')
        if self.last<t+window/2:
            return dict(status='pending')
        return dict(fit(self.tracks.get(key,()),t,window),available_s=self.last)
