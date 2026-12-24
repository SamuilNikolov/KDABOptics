"""Join delayed independent position timestamps and filter common hidden age."""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from math import isfinite

import numpy as np

from .latency_witness import PositionClock

# The latent state is additional age relative to the reported position epoch.
GRID = np.arange(-12,91,2,dtype=float)/100.
PRIOR = np.exp(-.5*(GRID/.045)**2)
PRIOR /= PRIOR.sum()
PRIOR = .35*PRIOR+.65/len(GRID)
HOLDS = {'declared':0.,'smooth':0.,'smooth_wait':.45,'matched_wait':.45,
         'filter':0.,'filter_wait':.45,'filter_long':1.15,'cautious':.45}
FIXED = tuple(HOLDS)
EAGER = {'eager':.45,'eager_long':1.15,'hybrid':.45}
HOLDS.update(EAGER)


@dataclass(frozen=True)
class Report:
    key: str
    snapshot: float
    declared: float
    arrival: float


@dataclass(frozen=True)
class Estimate:
    report: Report
    released: float
    epoch: float | None
    matched: bool
    width: float | None
    support: int


@lru_cache(maxsize=16)
def transition(steps):
    # A near-constant state with occasional abrupt changes or recovery.
    if type(steps)!=int or not 1<=steps<=12:
        raise ValueError('expected 1 through 12 one-second intervals')
    innovation = GRID[:,None]-GRID[None,:]
    kernel = np.exp(-.5*(innovation/.026)**2)
    kernel /= kernel.sum(axis=1,keepdims=True)
    return np.linalg.matrix_power(.88*kernel+.12*PRIOR[None,:],steps)


def likelihood(value):
    # Declared age is quantized. Use the same scale in every experiment.
    sigma = .085
    return .94*np.exp(-.5*((value-GRID)/sigma)**2)/(2.50662827463*sigma)+.06


def posterior(values,snapshot):
    """Fixed-lag smoothing with a robust observation mixture, no aircraft coordinates."""
    if not isfinite(snapshot) or any(not isfinite(t) or not isfinite(y) for t,y in values.items()):
        raise ValueError('invalid timing sample')
    stamps = sorted(set(values)|{snapshot})
    evidence = {t:likelihood(v) for t,v in values.items()}
    cache = {t:evidence.get(t,1.) for t in stamps}
    q = stamps.index(snapshot)
    forward = PRIOR*cache[stamps[0]]
    forward /= forward.sum()
    for a,b in zip(stamps[:q],stamps[1:q+1]):
        forward = (forward@transition(max(1,min(12,round(b-a)))))*cache[b]
        forward /= forward.sum()
    reverse = np.ones_like(PRIOR)
    for k in range(len(stamps)-1,q,-1):
        a,b = stamps[k-1:k+1]
        reverse = transition(max(1,min(12,round(b-a))))@(reverse*cache[b])
        reverse /= reverse.sum()
    mass = forward*reverse
    mass /= mass.sum()
    return GRID[np.searchsorted(np.cumsum(mass),[.1,.5,.9])].tolist()


class DelayedClock:
    """One target. The upstream producer must supply a shared position-message key.

    Consume reports and tags chronologically. Release strictly earlier deadlines
    before ingestion. Use inclusive=True on a tick after all inputs at that time.
    """
    def __init__(self,mode):
        if mode not in HOLDS:
            raise ValueError('unknown timing policy')
        self.mode = mode
        self.hold = HOLDS[mode]
        self.now = float('-inf')
        self.counts = Counter()
        self.reports = {}
        self.tags = {}
        self.pending = {}
        self.smooth = PositionClock('matched' if mode=='matched_wait' else 'smooth')

    def _clock(self,now):
        if not isfinite(now) or now<self.now:
            raise ValueError('use ordered arrival times')
        self.now = now

    def _key(self,key,now):
        self._clock(now)
        if type(key)!=str or not 0<len(key)<=120:
            raise ValueError('expected a position message key')
        if any(deadline<now for deadline in self.pending.values()):
            raise ValueError('release pending deadlines before input')
        self.reports = {k:r for k,r in self.reports.items() if now-r.arrival<=16.}
        self.tags = {k:v for k,v in self.tags.items() if now-v[0]<=16.}

    def report(self,r):
        self._key(r.key,r.arrival)
        if not (0<=r.arrival-r.snapshot<=3. and 0<=r.snapshot-r.declared<=.95):
            self.counts['age_out_of_scope'] += 1
            return
        if r.key in self.reports:
            old = self.reports[r.key]
            if (r.snapshot,r.declared)!=(old.snapshot,old.declared):
                raise ValueError('conflicting position timing for the same key')
            self.counts['duplicate_report'] += 1
            return
        if len(self.reports)>=64 or len(self.pending)>=16:
            raise ValueError('too many reports for a single 1 Hz track')
        if any(s.snapshot==r.snapshot for s in self.reports.values()):
            raise ValueError('multiple positions for the same target snapshot')
        self.reports[r.key] = r
        self.pending[r.key] = r.arrival+self.hold
        if self.mode in EAGER and self.matched(r) is not None:
            self.pending[r.key] = r.arrival

    def tag(self,key,epoch,now):
        self._key(key,now)
        if not isfinite(epoch) or epoch>now or now-epoch>5.:
            self.counts['invalid_tag'] += 1
            return
        if key in self.tags:
            if self.tags[key][1]!=epoch:
                self.tags[key] = (now,None)
                self.counts['conflict'] += 1
            else:
                self.counts['duplicate_tag'] += 1
            return
        if len(self.tags)>=128:
            raise ValueError('too many reference tags')
        if key in self.reports and key not in self.pending:
            self.counts['late'] += 1
        self.tags[key] = now,epoch
        if self.mode in EAGER and key in self.pending and self.matched(self.reports[key]) is not None:
            self.pending[key] = now

    def matched(self,r):
        tag = self.tags.get(r.key)
        if tag and tag[1] is not None and 0<=r.snapshot-tag[1]<=.95:
            return tag[1]
        return None

    def decision(self,r,due):
        tag = self.matched(r)
        width = None
        support = int(tag is not None)
        if self.mode=='declared':
            epoch = r.declared
        elif self.mode=='hybrid' and tag is not None:
            epoch = tag
        elif self.mode in ('smooth','smooth_wait','matched_wait'):
            epoch = self.smooth.update(r.arrival,r.snapshot,r.declared,tag)
        else:
            # All available side information is explicitly cut at the target deadline.
            values = {s.snapshot:s.declared-v for s in self.reports.values()
                      if -10.1<=s.snapshot-r.snapshot<=1.1 and s.arrival<=due
                      and s.key in self.tags and self.tags[s.key][0]<=due
                      and (v:=self.matched(s)) is not None}
            support = len(values)
            epoch = None
            if any(abs(r.snapshot-t)<=2.1 for t in values):
                lo,centre,hi = posterior(values,r.snapshot)
                width = hi-lo
                if self.mode!='cautious' or width<=.36:
                    epoch = min(r.snapshot,max(r.snapshot-.95,r.declared-centre))
        if epoch is not None and due-epoch>3.:
            epoch = None
            self.counts['expired'] += 1
        self.counts['emitted' if epoch is not None else 'unavailable'] += 1
        return Estimate(r,due,epoch,tag is not None,width,support)

    def release(self,now,inclusive=False):
        self._clock(now)
        out = []
        for key,due in sorted(self.pending.items(),key=lambda item:item[1]):
            if due<now or (inclusive and due==now):
                del self.pending[key]
                out.append(self.decision(self.reports[key],due))
        return out
