"""Use a locally timestamped side channel only with an exact position-message match."""
from math import isfinite

from .late_clock import DelayedClock,Estimate

POLICIES = ('declared','filter','embedded','arrival','agreement')
INGRESS = ('ingress','consensus','strict')


def combine(stamps,tolerance):
    """Take the median when all agree, else average only a unique agreeing pair."""
    a,b,c = sorted(stamps)
    if c-a<=tolerance:
        return b
    low,high = b-a<=tolerance,c-b<=tolerance
    if low==high:
        return None
    return .5*(a+b if low else b+c)


class ReceiverClock(DelayedClock):
    """Deduplicate before inspecting local transport, then join with the main stream.

    delivery is read on the camera clock. The receiver's own timestamp can be
    offset from that clock. It never determines when a message becomes available.
    """
    def __init__(self,policy,delay=.012,tolerance=.080,wire=.003):
        if policy not in POLICIES+INGRESS:
            raise ValueError('unknown local receiver strategy')
        if not (0.<=delay<=.5 and 0.<tolerance<=.5 and 0.<=wire<=.5):
            raise ValueError('invalid receiver calibration')
        super().__init__({'declared':'declared','filter':'eager'}.get(policy,'hybrid'))
        self.policy = policy
        self.delay = delay
        self.wire = wire
        self.tolerance = tolerance
        self.raw = {}

    def tag(self,key,epoch,now,ingress=None):
        self._key(key,now)
        self.raw = {k:t for k,t in self.raw.items() if now-t[0]<=16.}
        if not isfinite(epoch):
            raise ValueError('non-finite embedded clock')
        if ingress is not None and not isfinite(ingress):
            raise ValueError('non-finite ingress')
        if key in self.raw:
            if self.raw[key][1:]!=(epoch,ingress):
                self.counts['conflict'] += 1
                self.tags[key] = now,None
            else:
                self.counts['duplicate_tag'] += 1
            return
        if len(self.raw)>=128 or len(self.tags)>=128:
            raise ValueError('too many side-channel messages')
        self.raw[key] = now,epoch,ingress
        inferred = now-self.delay
        if self.policy in INGRESS:
            if ingress is None or not 0.<=now-ingress<=5.:
                self.counts['invalid_ingress'] += 1
                self.tags[key] = now,None
                return
            estimate = ingress-self.wire
            if self.policy=='consensus':
                estimate = combine((estimate,epoch,inferred),self.tolerance)
            if self.policy=='strict' and abs(estimate-epoch)>self.tolerance:
                estimate = None
            if estimate is None:
                self.counts['clock_disagreement'] += 1
                self.tags[key] = now,None
                return
        elif self.policy=='agreement':
            if abs(inferred-epoch)>self.tolerance:
                self.counts['clock_disagreement'] += 1
                self.tags[key] = now,None
                return
            # Prefer receipt at low latency, limit the effect of queue jitter.
            estimate = .75*inferred+.25*epoch
        elif self.policy=='arrival':
            estimate = inferred
        else:
            estimate = epoch
        if estimate>now+self.tolerance or estimate<now-5.:
            self.counts['invalid_tag'] += 1
            self.tags[key] = now,None
            return
        super().tag(key,min(now,estimate),now)

    def decision(self,r,due):
        # An actual conflict is stronger evidence than a missing tag. Never
        # substitute a prior timestamp for a known inconsistent pair.
        if self.policy!='declared' and r.key in self.tags and self.matched(r) is None:
            self.counts['withheld'] += 1
            self.counts['unavailable'] += 1
            return Estimate(r,due,None,False,None,0)
        return super().decision(r,due)


def dispatch(events,policy,delay=.012,tolerance=.080):
    clock = ReceiverClock(policy,delay,tolerance)
    results = []
    for now,kind,data in events:
        results.extend(clock.release(now))
        if kind==0:
            clock.tag(*data[:2],now,*data[2:])
        else:
            clock.report(data)
    if clock.pending:
        results.extend(clock.release(max(clock.pending.values()),True))
    return results,clock.counts
