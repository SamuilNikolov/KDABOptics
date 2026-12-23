"""Velocity comparisons under competing distance assumptions on one visual track."""
from collections import deque
import math

import numpy as np

from .bearing_rate import compare,plane

SCALES = ('reported','ray','span','midpoint','segment','free')
POINTS = SCALES[:4]


def nearest(velocity,rate,lo=0.,hi=math.inf):
    """Residual at the nonnegative scale most favorable to agreement.

    This is a per-observation lower bound on the norm if the true distance
    lies inside the assumed interval and the measured angular rate is exact.
    It is not an independent range observation or a full velocity estimate.
    """
    z,w = np.asarray(velocity,float),np.asarray(rate,float)
    if (z.shape!=(2,) or w.shape!=(2,) or not np.isfinite(z).all() or not np.isfinite(w).all()
            or not 0<=lo<=hi or not math.isfinite(lo)):
        raise ValueError('invalid velocity profile')
    norm = math.hypot(*w)
    if norm==0.:
        return z.copy()
    direction = w/norm
    amplitude = min(hi*norm,max(lo*norm,float(z@direction)))
    return z-direction*amplitude


def residuals(estimate,point,velocity):
    """Only association, geometry and the two channels under comparison enter here."""
    if estimate['status']!='estimated' or velocity is None:
        return {}
    span = estimate.get('span_m')
    old = compare(estimate,point,velocity,span)
    if old['status']!='estimated':
        return {}
    d = old['reported_range_m']
    z = plane(np.asarray(estimate['ray_enu']))@np.asarray(velocity,float)
    w = np.asarray(estimate['rate_rad_s'],float)
    data = dict(reported=np.asarray(old['at_report_range_mps']),ray=z-d*w,free=nearest(z,w))
    if span is not None:
        lo,hi = sorted((d,span))
        data.update(span=np.asarray(old['span_delta_mps']),midpoint=z-.5*(d+span)*w,
                    segment=nearest(z,w,lo,hi))
    return data


class Votes:
    """Three-packet rule with separate support checks per distance source."""
    def __init__(self,hz=5):
        if hz not in (1,2,5,10):
            raise ValueError('invalid packet frequency')
        self.values = {k:deque(maxlen=3) for k in SCALES}
        self.last = -math.inf
        self.track = None
        self.gap = 1.5/hz

    def push(self,stamp,estimate,point,velocity):
        if not math.isfinite(stamp) or stamp<=self.last:
            raise ValueError('non-increasing report time')
        data = residuals(estimate,point,velocity)
        track = estimate.get('track')
        restart = self.track!=track or stamp-self.last>self.gap
        self.track,self.last = track,stamp
        result = {}
        for k,q in self.values.items():
            if restart or k not in data:
                q.clear()
            if k not in data:
                continue
            q.append(data[k])
            # Each profiled vector has its own best scale. A small norm of
            # the vector average cannot establish agreement at one distance.
            score = float(np.linalg.norm(np.mean(q,axis=0))) if len(q)==3 else None
            result[k] = (data[k],score)
        return result
