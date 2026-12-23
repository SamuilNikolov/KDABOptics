"""Causal ground speed and vertical rate probes for saved visual tracks."""
from collections import deque

import numpy as np

from .geometry import fit,intersection

WINDOWS = (1.5,4.5)
MAX_GAP = .25
SOURCES = ('span','assume_07R')


def optical_position(observation,source):
    """Apply the same type and metric availability gate to both geometry models."""
    if source not in SOURCES:
        raise ValueError('unsupported range source')
    metric = observation['metric']
    if metric is None or not observation['visual_model']:
        return None
    if (metric['method']!='frontal_span' or observation['model']!=observation['visual_model']
            or observation['status']!='conditional'):
        raise ValueError('expected a visual-only span estimate')
    eye = np.asarray(observation['eye_enu'],float)
    ray = np.asarray(observation['ray_enu'],float)
    distance = metric['range_m']
    if (eye.shape!=(3,) or ray.shape!=(3,) or not np.isfinite(eye).all()
            or not np.isclose(np.linalg.norm(ray),1.,rtol=1.e-6)
            or not np.isfinite(distance) or distance<=0
            or not np.allclose(eye+distance*ray,metric['enu_m'],atol=1.e-5,rtol=0)):
        raise ValueError('inconsistent optical location')
    if source=='assume_07R':
        distance = intersection(eye,ray,'07R')
        if not np.isfinite(distance):
            return None
    return eye+distance*ray,distance


def estimate(history,t,window):
    """Robust fit on past positions only, with explicit reasons for abstention."""
    samples = [row for row in history if t-row[0]<=window+1.e-8]
    if len(samples)<8 or t-samples[0][0]<.8*window-1.e-8:
        return dict(status='warmup')
    times = np.array([row[0] for row in samples])
    positions = np.stack([row[1] for row in samples])
    origin,velocity = fit(times,positions)
    error = positions-origin-(times-t)[:,None]*velocity
    residual = float(np.median(np.linalg.norm(error,axis=1)))
    speed = float(np.hypot(*velocity[:2]))
    climb = float(velocity[2])
    if not np.isfinite([speed,climb,residual]).all():
        raise ValueError('nonfinite motion estimate')
    # Same diagnostic limits as the existing centerline estimator. Retain
    # rejected fits for offline error analysis, never publish them as speeds.
    status = ('implausible' if speed>140 or abs(climb)>30 else
              'scatter' if residual>=max(3.,.009*samples[-1][2]) else 'accepted')
    return dict(status=status,speed_mps=speed,climb_mps=climb,residual_m=residual,
                observations=len(samples),span_s=t-times[0])


class Velocity:
    """Separate histories for independent track IDs and a single geometry assumption."""
    def __init__(self,source):
        if source not in SOURCES:
            raise ValueError('unknown source')
        self.source = source
        self.history = {}
        self.last = None

    def step(self,t,observations):
        if not np.isfinite(t) or (self.last is not None and t<=self.last):
            raise ValueError('expected increasing timestamps')
        if len({o['track'] for o in observations})!=len(observations):
            raise ValueError('duplicate visual track')
        self.last = t
        self.history = {k:q for k,q in self.history.items() if t-q[-1][0]<=MAX_GAP+1.e-8}
        result = {}
        for obs in observations:
            track,label = obs['track'],obs['visual_model']
            q = self.history.get(track)
            if q and label and q[-1][3]!=label:
                self.history.pop(track)
            position = optical_position(obs,self.source)
            if position is None:
                reason = 'no_visual_pose' if not label or obs['metric'] is None else 'no_intersection'
                result[track] = {w:dict(status=reason) for w in WINDOWS}
                continue
            q = self.history.setdefault(track,deque())
            while q and t-q[0][0]>max(WINDOWS)+1.e-8:
                q.popleft()
            q.append((t,*position,label))
            result[track] = {w:estimate(q,t,w) for w in WINDOWS}
        return result
