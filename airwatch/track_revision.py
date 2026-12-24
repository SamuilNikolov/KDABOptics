"""Causal refinement of the first camera-supported displacement under a fixed split."""
from math import isfinite

import numpy as np

from .epoch_shift import GAP
from .ray_path import PathMonitor

HORIZONS = (0.,1.5,3.5)


def refit(fixes,k):
    """Generalized least squares on a fixed pre/post split in position space.

    The position error includes time jitter projected onto speed. Integrating
    noisy trapezoidal velocity samples couples consecutive position residuals.
    Estimate a common intercept and a step following local travel direction.
    """
    n = len(fixes)
    if not 3<=k<=n-3:
        raise ValueError('need three or more fixes on each side')
    t = np.array([f.t for f in fixes],float)
    p = np.array([f.point for f in fixes],float)
    v = np.array([f.speed for f in fixes],float)
    if not (np.isfinite(t).all() and np.isfinite(p).all() and np.isfinite(v).all()):
        raise ValueError('invalid trajectory')
    dt = np.diff(t)
    norm = np.linalg.norm(v,axis=1)
    if dt.min()<.25 or dt.max()>GAP or norm.min()<8. or norm.max()>90.:
        return None
    axis = v.mean(axis=0)
    if np.linalg.norm(axis)<1.:
        return None
    axis /= np.linalg.norm(axis)
    speed = v@axis
    if np.any(speed<.94*norm):
        return None
    # Accumulate the exact linear weights for each velocity observation.
    op = np.zeros((n,n))
    j = np.arange(n-1)
    op[j+1,j] = op[j+1,j+1] = .5*dt
    op = np.cumsum(op,axis=0)
    residual = (p-p[0])@axis-op@speed
    t -= t[0]
    lag = np.abs(t[:,None]-t)
    cov = 9.*np.exp(-lag/1.90)+np.outer(speed,speed)*(.05**2+.09**2*np.exp(-lag/.52))
    cov += .45**2*np.outer(t,t)+.5**2*(op@op.T)+.01*np.eye(n)
    design = np.column_stack((np.ones(n),(np.arange(n)>=k)*speed/norm))
    precision = np.linalg.solve(cov,design)
    gain = np.linalg.solve(precision.T@design,precision.T)
    estimate = float(gain[1]@residual)
    sd = float(np.sqrt(gain[1]@cov@gain[1]))
    return estimate,sd


class TrackRevision(PathMonitor):
    """One first response per recording. Keep the original decision immutable."""
    def __init__(self,gate='path_level'):
        super().__init__()
        if gate not in ('level','path_level'):
            raise ValueError('unsupported optical rule')
        self.gate = gate
        self.initial = None
        self.closed = False
        self.history = []
        self.results = []

    def push(self,fix,camera,now):
        row = super().push(fix,camera,now)
        row['revision'] = None
        if self.closed:
            return row
        if self.initial is None:
            if self.gate not in row['path_checks']:
                return row
            m = row['change']
            self.k = m['before']
            self.initial = dict(decision=now,epoch=fix.t,estimate=m['estimate_m'],sd=m['sigma_m'],
                                speed=m['speed_mps'],scatter=m['scatter'],z=abs(m['z']),
                                strength=m['advantage'],before=self.k,after=m['after'])
            self.history = [f for f,_,_ in self.buffer]
            self.link = self.buffer[-1][1]
            result = self.record(now,m['estimate_m'],m['sigma_m'])
        else:
            if (not isfinite(now) or now<self.initial['decision'] or
                    now-self.initial['decision']>max(HORIZONS) or len(self.buffer)<2
                    or self.buffer[-1][1]!=self.link or self.buffer[-2][0]!=self.history[-1]):
                self.closed = True
                return row
            self.history.append(fix)
            revised = refit(self.history,self.k)
            if revised is None:
                self.closed = True
                return row
            result = self.record(now,*revised)
        row['revision'] = dict(result,first_s=self.initial['decision'],first_m=self.initial['estimate'])
        return row

    def record(self,now,estimate,sd):
        item = dict(available_s=now,estimate_m=estimate,sigma_m=sd,n=len(self.history))
        self.results.append(item)
        return item

    def at(self,horizon):
        if not self.results or horizon not in HORIZONS:
            raise ValueError('unsupported revision')
        return next(r for r in reversed(self.results)
                    if r['available_s']-self.initial['decision']<=horizon and
                    (horizon>0. or r is self.results[0]))
