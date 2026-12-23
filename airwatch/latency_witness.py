"""Assess a second per-position timestamp with incomplete matches at 1 Hz."""
from dataclasses import replace
from math import isfinite
from statistics import median

import numpy as np

from .freshness import triple
from .freshness_trials import draw,signature
from .latency_bank import histories,simulate,SHIFTS

METHODS = ('original','matched','carry','smooth','blend')
CONDITIONS = ('precise','moderate','noisy','sparse','shared','skew','outliers','lost_burst')
SIZES = ((10,65),(15,35),(20,40),(30,60),(25,50))
OFFSETS = (0.,-2.,2.)


class PositionClock:
    """Process one target in arrival order. A witness is already matched on receipt.

    The historical offset is strictly backward looking in both delivery and
    snapshot time. Never estimate missing ages from aircraft positions.
    """
    def __init__(self,mode):
        if mode not in METHODS:
            raise ValueError('unknown timing method')
        self.mode = mode
        self.history = []
        self.latest = float('-inf')

    def update(self,arrival,snapshot,declared,witness=None):
        if not (all(isfinite(x) for x in (arrival,snapshot,declared)) and
                self.latest<=arrival and 0<=arrival-snapshot<=3. and 0<=snapshot-declared<=.95):
            raise ValueError('invalid report times')
        self.latest = arrival
        if self.mode=='original':
            return declared
        if witness is not None and not (isfinite(witness) and 0<=snapshot-witness<=.95):
            witness = None
        earlier = [v for t,v in self.history if 0<snapshot-t<=2.1]
        bias = median(earlier) if earlier else None
        if witness is None:
            if bias is None or self.mode=='matched':
                return None
            delta = bias
        else:
            delta = declared-witness
            self.history.append((snapshot,delta))
            self.history = self.history[-6:]
            if self.mode=='smooth' and bias is not None and abs(delta-bias)<.20:
                delta = .5*(delta+bias)
            if self.mode=='blend' and bias is not None:
                delta = median([*earlier,delta])
        return min(snapshot,max(snapshot-.95,declared-delta))


def observe(scene,seed,name,profile):
    """Synthesize metadata quality. No true state time reaches the filter."""
    if profile not in CONDITIONS:
        raise ValueError('unknown condition')
    source = {p:(start,packets,repeats) for p,start,_,packets,repeats in histories(scene,seed,name)
              if p in ('hidden','tagged')}
    start,packets,repeats = source['hidden']
    tags = source['tagged'][1]
    rng = np.random.default_rng(int(signature(['witness',seed,name])[:16],16))
    witness = {}
    for i,(fix,_) in packets.items():
        stamp = float(scene[7][i])
        if i not in tags:
            continue
        epoch = tags[i][0].t
        if (profile=='sparse' and rng.random()<.5 or
                profile=='lost_burst' and start-1.<=stamp<start+2.):
            continue
        if profile=='shared':
            epoch = fix.t
        elif profile=='skew':
            epoch -= .14
        elif profile=='outliers' and rng.random()<.08:
            epoch -= .4
        sigma = {'moderate':.075,'noisy':.15}.get(profile,.02)
        age = float(np.clip(stamp-epoch+rng.normal(0.,sigma),0.,.94))
        witness[i] = stamp-age
    return start,packets,repeats,witness


def transform(scene,packets,witness,mode,sizes,onset):
    clock = PositionClock(mode)
    result = {}
    lo,hi = sizes
    target = (0,lo,-lo,hi,-hi)
    for i in sorted(packets,key=lambda j:packets[j][0].arrival):
        f,_ = packets[i]
        stamp = float(scene[7][i])
        if f.arrival-stamp>3.:
            continue
        epoch = clock.update(f.arrival,stamp,f.t,witness.get(i))
        if epoch is None:
            continue
        # The injection uses the noisy reported travel direction, with no oracle heading.
        axis = np.asarray(f.speed)/np.linalg.norm(f.speed)
        states = {k:triple(f.point+s*axis*(stamp>=onset)) for k,s in zip(SHIFTS,target,strict=True)}
        result[i] = replace(f,t=epoch),states
    return result


def replay(name,seed,folder,fleet,profile,sizes,offset):
    scene = draw(name,seed,folder,fleet)
    start,packets,repeats,witness = observe(scene,seed,name,profile)
    lo,hi = sizes
    onset = start+offset
    for mode in METHODS:
        samples = transform(scene,packets,witness,mode,sizes,onset)
        raw = simulate(scene,onset,samples,repeats)
        rows = {str(s):raw[k] for k,s in zip(SHIFTS,(0,lo,-lo,hi,-hi),strict=True)}
        yield dict(clip=name,seed=seed,profile=mode,rows=rows)
