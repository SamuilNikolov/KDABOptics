"""Compare shared seconds with shared metres on independent 1 Hz reference tracks."""
from dataclasses import dataclass
from math import isfinite,sqrt

import numpy as np

from .epoch_shift import GAP,HISTORY
from .freshness import Fix


@dataclass(frozen=True)
class Sample:
    source: str
    snapshot: float
    available: float
    fix: Fix
    linked: bool = False


@dataclass(frozen=True)
class Contrast:
    source: str
    left: float
    right: float
    rate: float
    rhs: float
    precision: float
    linked: bool


@dataclass(frozen=True)
class Decision:
    kind: str
    available: float
    after: float
    through: float
    lag_s: float
    shortfall_m: float
    gain: float
    advantage: float
    scatter: float
    sources: int
    linked: int
    lag_sigma_s: float

    @property
    def boundary(self):
        return .5*(self.after+self.through)


def contrasts(records,cross=None):
    """One term per possible split. Inputs are one peer's released observations."""
    if not records:
        return []
    source = records[-1].source
    seq = []
    for r in records:
        if r.source!=source or not r.fix.t<=r.snapshot<=r.fix.arrival<=r.available:
            raise ValueError('invalid reference track')
        if not r.fix.speed or not r.fix.point or r.available-r.fix.t>3.:
            seq.clear()
            continue
        if seq and (not .25<=r.fix.t-seq[-1].fix.t<=GAP or r.snapshot<=seq[-1].snapshot):
            seq.clear()
        seq.append(r)
    seq = seq[-HISTORY:]
    n = len(seq)
    if n<5:
        return []
    t = np.asarray([r.fix.t for r in seq])
    x = np.asarray([r.fix.point for r in seq])
    v = np.asarray([r.fix.speed for r in seq])
    if not np.isfinite(x).all() or not np.isfinite(v).all():
        raise ValueError('nonfinite reference')
    speed = np.linalg.norm(v,axis=1)
    axis = v.mean(axis=0)
    if speed.min()<8. or speed.max()>90. or np.linalg.norm(axis)<1.:
        return []
    axis /= np.linalg.norm(axis)
    rate = v@axis
    if (rate<.94*speed).any():
        return []
    # Same error scales as epoch_shift.fit. Positive residual means lag.
    dt = np.diff(t)
    mid = .5*(rate[1:]+rate[:-1])
    residual = mid*dt-np.diff(x,axis=0)@axis
    tau = np.abs(t[:,None]-t)
    q = 9.*np.exp(-tau/1.9)+np.outer(rate,rate)*(.05**2+.09**2*np.exp(-tau/.52))
    cov = np.diff(np.diff(q,axis=0),axis=1)+.45**2*np.outer(dt,dt)
    # Trapezoidal integration of noisy endpoint velocities.
    a = np.zeros((n-1,n))
    i = np.arange(n-1)
    a[i,i] = a[i,i+1] = .25*dt
    cov += a@a.T+.01*np.eye(n-1)
    precision = np.linalg.solve(cov,np.eye(n-1))
    rhs = precision@residual
    if cross is not None:
        for j in range(2,n-2):
            for k in range(2,n-2):
                cross[seq[j].snapshot,seq[k].snapshot] = float(precision[j,k])
    return [Contrast(source,seq[j].snapshot,seq[j+1].snapshot,float(mid[j]),
                     float(rhs[j]),float(precision[j,j]),
                     any(r.linked for r in seq[j-1:j+1]) and any(r.linked for r in seq[j+1:j+3]))
            for j in range(2,n-2)]


def compare(terms,now,require_links=0):
    """Profile each model over a common unknown split, including competing splits."""
    if not isfinite(now) or require_links<0:
        raise ValueError('invalid evaluation time or minimum links')
    ends = sorted({r.right for r in terms if 0<=now-r.right<=6.})
    fits = []
    for end in ends:
        rows = [r for r in terms if r.left<end<=r.right]
        if len(rows)<3:
            continue
        if len({r.source for r in rows})!=len(rows):
            raise ValueError('duplicate reference source')
        links = sum(r.linked for r in rows)
        if links<require_links:
            continue
        # Both models have one free coefficient. Use identical support at a given split.
        aa = sum(r.precision*r.rate**2 for r in rows)
        bb = sum(r.precision for r in rows)
        at = sum(r.rhs*r.rate for r in rows)
        bt = sum(r.rhs for r in rows)
        score_t,score_m = at**2/aa,bt**2/bb
        scatter = sum(r.rhs**2/r.precision for r in rows)-max(score_t,score_m)
        fits.append((score_t,score_m,at/aa,bt/bb,scatter,rows))
    if not fits:
        return None
    t,m,lag,shortfall,scatter,rows = max(fits,key=lambda x:max(x[:2]))
    best_t = max(x[0] for x in fits)
    best_m = max(x[1] for x in fits)
    difference = best_t-best_m
    gain = max(t,m)
    direction = 1. if (lag if t>=m else shortfall)>0 else -1.
    coherent = sum(r.rhs*direction>1.5*sqrt(r.precision) for r in rows)
    if gain<25.:
        kind = 'quiet'
    elif scatter>5.*(len(rows)-1) or coherent<3:
        kind = 'heterogeneous'
    elif difference>5. and abs(lag)<=.85:
        kind = 'time'
    elif difference< -5.:
        kind = 'distance'
    else:
        kind = 'ambiguous'
    return Decision(kind,now,max(r.left for r in rows),min(r.right for r in rows),
                    lag,shortfall,gain,difference,max(0.,scatter),len(rows),sum(r.linked for r in rows),
                    1./sqrt(sum(r.precision*r.rate**2 for r in rows)))


def terms_at(target,tracks,now):
    """Never include the target, future samples or a track stale at this query."""
    result = []
    for source,track in tracks.items():
        if source==target:
            continue
        seq = [r for r in track if r.available<=now]
        if any(r.source!=source for r in seq):
            raise ValueError('misidentified peer')
        if seq and 0<=now-seq[-1].snapshot<=2.75:
            result.extend(contrasts(seq))
    return result
