"""Mean transverse velocity discrepancies from two optical bearings and a packet path."""
from collections import deque
import math

import numpy as np

from .bearing_rate import plane
from .scale_velocity import nearest

INTERVALS = (5,10,20)
SCALES = ('ray','span','span10','span20','segment','free')
POINTS = SCALES[:2]


def bisector(a,b):
    """A fixed tangent plane cancels the unknown difference of the two endpoint ranges."""
    rays = np.asarray([a,b],float)
    if (rays.shape!=(2,3) or not np.isfinite(rays).all() or
            np.max(abs(np.linalg.norm(rays,axis=1)-1.))>1.e-6):
        raise ValueError('expected unit sightlines')
    rays /= np.linalg.norm(rays,axis=1)[:,None]
    v = rays.sum(axis=0)
    if np.linalg.norm(v)<1.e-6:
        return None
    return plane(v/np.linalg.norm(v))


def weights(t):
    """Normalized trapezoidal integration. Endpoints at actual report times."""
    t = np.asarray(t,float)
    dt = np.diff(t)
    if (t.ndim!=1 or len(t)<2 or not np.isfinite(t).all()
            or np.any(dt<=0.) or np.any(dt>.3000001)):
        raise ValueError('broken report sequence')
    return (np.r_[0.,dt]+np.r_[dt,0.])/(2.*(t[-1]-t[0]))


def compare(t,velocities,first,last,reported_distance=None,span_distance=None):
    """Distances are arithmetic means at the endpoints, never fitted using reference data."""
    w = weights(t)
    v = np.asarray(velocities,float)
    if v.shape!=(len(w),3) or not np.isfinite(v).all():
        raise ValueError('invalid velocity sequence')
    basis = bisector(first,last)
    if basis is None:
        return {}
    rate = basis@np.subtract(last,first)/(t[-1]-t[0])
    z = basis@(w@v)
    out = dict(free=nearest(z,rate))
    for d in (reported_distance,span_distance):
        if d is not None and not 0.<d<math.inf:
            raise ValueError('nonpositive distance')
    if reported_distance is not None:
        out['ray'] = z-reported_distance*rate
    if span_distance is not None:
        out['span'] = z-span_distance*rate
        for k in (10,20):
            d = span_distance*k/100.
            out['span'+str(k)] = nearest(z,rate,span_distance-d,span_distance+d)
        if reported_distance is not None:
            out['segment'] = nearest(z,rate,*sorted([reported_distance,span_distance]))
    return out


class Observer:
    """Consecutive 5 Hz packets. A centered bearing fit must already be available."""
    def __init__(self):
        self.q = deque(maxlen=max(INTERVALS)+1)
        self.last = -math.inf

    def push(self,t,estimate,position,velocity,epoch=None):
        if not self.last<t<math.inf:
            raise ValueError('expected increasing times')
        gap = t-self.last
        self.last = t
        if estimate['status']!='estimated' or velocity is None:
            self.q.clear()
            return {}
        if estimate['t']!=t or estimate['available_s']<t:
            raise ValueError('wrong bearing time')
        key = epoch,estimate['track']
        eye = np.asarray(estimate['eye_enu'],float)
        ray = np.asarray(estimate['ray_enu'],float)
        speed = np.asarray(velocity,float)
        if (eye.shape!=(3,) or ray.shape!=(3,) or speed.shape!=(3,)
                or not np.isfinite([eye,ray,speed]).all() or abs(np.linalg.norm(ray)-1.)>1.e-6):
            raise ValueError('invalid optical or velocity sample')
        q = self.q
        if q and (gap>.3000001 or q[-1][1]!=key or np.linalg.norm(q[0][2]-eye)>.01):
            q.clear()
        reported = None
        if position is not None:
            x = np.asarray(position,float)-eye
            if x.shape!=(3,) or not np.isfinite(x).all():
                raise ValueError('invalid ENU position')
            if ray@x>0.:
                reported = float(np.linalg.norm(x))
        span = estimate.get('span_m')
        if span is not None and not 0.<span<math.inf:
            raise ValueError('invalid span distance')
        q.append((t,key,eye.copy(),ray.copy(),speed.copy(),reported,span))
        result = {}
        for n in INTERVALS:
            if len(q)<=n:
                continue
            history = list(q)[-n-1:]
            def mean(col):
                a,b = history[0][col],history[-1][col]
                return None if a is None or b is None else .5*(a+b)
            values = compare([a[0] for a in history],[a[4] for a in history],
                             history[0][3],history[-1][3],mean(5),mean(6))
            if values:
                result[n] = values
        return result
