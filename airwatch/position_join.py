"""Causal matching of position updates when no common message key is available."""
from collections import Counter,deque
from dataclasses import dataclass
from math import atan2,degrees,hypot,isfinite
from statistics import median

STRATEGIES = ('declared','nearest','unique','velocity','track','bits2','bits4','bits8','key')


def vector_tag(speed):
    """An experimental auxiliary field. Use only when co-reported at both ends."""
    x,y,z = speed
    if not all(isfinite(v) for v in speed):
        raise ValueError('invalid auxiliary velocity')
    return round(2.*hypot(x,y)),round(degrees(atan2(x,y)))%360,round(2.*z)


@dataclass(frozen=True)
class Observation:
    epoch: float
    auxiliary: tuple | None = None
    token: int | None = None


class Match:
    """One known aircraft per instance. Observations have no position payload.

    Calls must be made in availability order. The consumer supplies a unique
    local time for each observed update. A short token is upstream metadata,
    never an aircraft identity or a value computed from the suspected position.
    """
    def __init__(self,mode):
        if mode not in STRATEGIES:
            raise ValueError('unsupported join')
        self.mode = mode
        self.clock = self.previous = self.snapshot = float('-inf')
        self.log = Counter()
        self.recent = {}
        self.lags = deque(maxlen=3)

    def advance(self,now):
        if not isfinite(now) or now<self.clock:
            raise ValueError('expected ordered delivery')
        self.clock = now
        self.recent = {t:v for t,v in self.recent.items() if now-t<=6.}

    def observe(self,now,obs):
        self.advance(now)
        t = obs.epoch
        if not isfinite(t) or t>now or now-t>6.:
            raise ValueError('invalid capture time')
        if t in self.recent:
            if self.recent[t]!=obs:
                raise ValueError('conflicting capture')
            self.log['duplicate'] += 1
            return
        if len(self.recent)>=128:
            raise ValueError('too many captures for one target')
        self.recent[t] = obs

    def compatible(self,obs,report):
        if self.mode in ('velocity','track'):
            return obs.auxiliary is not None and obs.auxiliary==report.auxiliary
        if self.mode=='key' or self.mode.startswith('bits'):
            if obs.token is None or report.token is None:
                return False
            if self.mode=='key':
                return obs.token==report.token
            bits = int(self.mode[4:])
            return (obs.token^report.token)&((1<<bits)-1)==0
        return True

    def choose(self,now,snapshot,report):
        self.advance(now)
        t = report.epoch
        if not (0.<=now-snapshot<=3. and 0.<=snapshot-t<=1.9):
            self.log['invalid'] += 1
            return None
        if snapshot<=self.snapshot:
            self.log['old'] += 1
            return None
        self.snapshot = snapshot
        if self.mode=='declared':
            return t
        # Allow coarse position ages rounded to the nearest 100 milliseconds.
        # Retain the last selected pulse as a candidate so a repeated snapshot
        # cannot silently substitute the next pulse for it.
        usable = [p for p,obs in self.recent.items()
                  if self.previous<=p<=snapshot and -.075<=t-p<=.75 and self.compatible(obs,report)]
        if not usable:
            self.log['unmatched'] += 1
            return None
        if len(usable)>1:
            self.log['ambiguous'] += 1
            if self.mode=='nearest':
                usable = [min(usable,key=lambda p:(abs(t-p),p))]
            elif self.mode=='track':
                history = [lag for stamp,lag in self.lags if snapshot-stamp<=2.2]
                if history:
                    prior = median(history)
                    usable = [p for p in usable if abs(t-p-prior)<.10]
            if len(usable)!=1:
                return None
        epoch = usable[0]
        if epoch==self.previous:
            self.log['same_capture'] += 1
            return None
        self.previous = epoch
        self.lags.append((snapshot,t-epoch))
        return epoch
