"""Bounded waiting for positions missing an independent measurement timestamp."""
from dataclasses import dataclass
from math import isfinite

METHODS = ('skip','carry','wait_only','nearest','linear','guard','smooth')


@dataclass(frozen=True)
class Observation:
    key: int
    epoch: float
    arrived: float
    stamp: float | None


@dataclass(frozen=True)
class Release:
    key: int
    at: float
    lag: float


class Bridge:
    """Use only released clock observations. No position residuals or identities."""
    def __init__(self,method,hold=1.8):
        if method not in METHODS or not 0.<=hold<=2.8:
            raise ValueError('invalid clock bridge')
        self.method,self.hold = method,hold
        self.previous = None
        self.pending = []
        self.now = self.epoch = float('-inf')

    def deadline(self,o):
        return min(o.arrived+self.hold,o.epoch+2.85)

    def emit(self,o,at,right):
        left = self.previous
        if left and o.epoch-left.epoch>4.25:
            left = None
        if right and right.epoch-o.epoch>3.:
            right = None
        if not left and not right:
            return []
        if self.method=='wait_only' and not left:
            return []
        if left:
            a = left.epoch-left.stamp
        if right:
            b = right.epoch-right.stamp
        if not left:
            lag = b
        elif not right or self.method=='wait_only':
            lag = a
        else:
            w = (o.epoch-left.epoch)/(right.epoch-left.epoch)
            if self.method=='guard' and abs(b-a)>.3:
                return []
            if self.method=='nearest':
                lag = a if w<=.5 else b
            else:
                lag = (1.-w)*a+w*b
        return [Release(o.key,at,lag)]

    def advance(self,now,inclusive=True):
        if not isfinite(now) or now<self.now:
            raise ValueError('expected ordered delivery')
        self.now = now
        out = []
        while self.pending:
            o = self.pending[0]
            deadline = self.deadline(o)
            if deadline>now or deadline==now and not inclusive:
                break
            self.pending.pop(0)
            out.extend(self.emit(o,deadline,None))
        return out

    def push(self,o):
        if (not isfinite(o.epoch) or o.epoch<=self.epoch or not 0.<=o.arrived-o.epoch<=3.
                or o.stamp is not None and not -.75<=o.epoch-o.stamp<=2.):
            raise ValueError('invalid clock observation')
        out = self.advance(o.arrived,False)
        self.epoch = o.epoch
        if o.stamp is None:
            if self.method=='carry':
                out.extend(self.emit(o,o.arrived,None))
            elif self.method!='skip' and self.deadline(o)>=o.arrived:
                self.pending.append(o)
            return out
        for missing in self.pending:
            out.extend(self.emit(missing,o.arrived,o))
        self.pending.clear()
        lag = o.epoch-o.stamp
        if (self.method=='smooth' and self.previous and o.epoch-self.previous.epoch<=2.25):
            prev = self.previous.epoch-self.previous.stamp
            if abs(lag-prev)<=.3:
                lag = .55*lag+.45*prev
        self.previous = Observation(o.key,o.epoch,o.arrived,o.epoch-lag)
        out.append(Release(o.key,o.arrived,lag))
        return out
