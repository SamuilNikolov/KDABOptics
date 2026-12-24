"""Bridge missing position times or wait for support for a sudden lag change."""
from dataclasses import dataclass

from .position_join import Match

MODES = ('key','key_carry','key_confirm','track','track_carry','track_confirm',
         'bits4','bits4_carry','bits4_confirm')


@dataclass(frozen=True)
class Pending:
    ref: object
    snapshot: float
    stated: float
    capture: float | None
    arrived: float

    @property
    def lag(self):
        return self.stated-self.capture if self.capture is not None else None


class Bridge:
    """One known target. The caller supplies ordered observations and ticks."""
    def __init__(self,mode):
        if mode not in MODES:
            raise ValueError('unknown bridge policy')
        base,_,self.policy = mode.partition('_')
        self.matcher = Match(base)
        self.anchor = self.pending = None
        self.emitted = float('-inf')

    def release(self,item,now,lag=None):
        t = item.capture if lag is None else min(item.snapshot,item.stated-lag)
        if t is None or t-self.emitted<.2 or now-t>3.:
            return []
        self.emitted = t
        return [(item.ref,t,now,lag is None)]

    def expire(self,now,inclusive=False):
        self.matcher.advance(now)
        if self.pending and (now>self.pending.arrived+1.45 or
                             inclusive and now==self.pending.arrived+1.45):
            self.matcher.log['expired'] += 1
            self.pending = None

    def observe(self,now,obs):
        self.expire(now)
        self.matcher.observe(now,obs)

    def report(self,ref,now,snapshot,obs):
        self.expire(now)
        prior = self.matcher.snapshot
        repeated = self.matcher.log['same_capture']
        t = self.matcher.choose(now,snapshot,obs)
        if self.matcher.snapshot==prior or self.matcher.log['same_capture']>repeated:
            return []
        item = Pending(ref,snapshot,obs.epoch,t,now)
        lag = item.lag
        if self.anchor and snapshot-self.anchor.snapshot>2.2:
            self.anchor = None
        if not self.policy:
            return self.release(item,now)
        if self.policy=='carry':
            if t is not None:
                self.anchor = item
                return self.release(item,now)
            return self.release(item,now,self.anchor.lag) if self.anchor else []

        # At most one unresolved update. No use of a later response before
        # delivery. If evidence is insufficient, drop the pending report.
        out = []
        if self.pending:
            p,self.pending = self.pending,None
            if lag is not None and snapshot-p.snapshot<=1.2:
                if p.lag is not None and abs(lag-p.lag)<=.11:
                    out.extend(self.release(p,now))
                    self.anchor = p
                elif self.anchor and abs(lag-self.anchor.lag)<=.11:
                    out.extend(self.release(p,now,.5*(lag+self.anchor.lag)))
        if lag is not None and (not self.anchor or abs(lag-self.anchor.lag)<=.11):
            out.extend(self.release(item,now))
            self.anchor = item
        elif self.anchor:
            self.pending = item
        return out


def dispatch(scene,events,mode):
    bridge = Bridge(mode)
    selected = {}
    direct = set()
    wait = {}
    arrivals = {}
    for now,kind,i,obs in events:
        if now>scene[2][0]['t']+16.:
            break
        if kind==0:
            bridge.observe(now,obs)
        elif i not in arrivals:
            arrivals[i] = now
            for ref,epoch,due,observed in bridge.report(i,now,float(scene[7][i]),obs):
                selected[ref] = epoch,due
                wait[ref] = due-arrivals[ref]
                if observed:
                    direct.add(ref)
    return selected,bridge.matcher.log,direct,sum(wait.values())
