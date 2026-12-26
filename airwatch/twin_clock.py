"""Merge two already keyed receipt streams before a 1 Hz position check."""
from collections import deque
from math import isfinite
from statistics import median

from .position_bridge import Bridge

MODES = ('a','b','earliest','paired','prefer','direct')


class Receipts:
    """A and B supply capture times on a common clock. No position inputs."""
    def __init__(self,mode):
        if mode not in MODES:
            raise ValueError('unknown timing policy')
        self.mode = mode
        self.cache = {}
        self.recent = deque(maxlen=3)
        self.clock = float('-inf')

    def advance(self,now):
        if not isfinite(now) or now<self.clock:
            raise ValueError('use delivery order')
        self.clock = now
        self.cache = {k:v for k,v in self.cache.items() if now-v[0]<=6.}
        while self.recent and now-self.recent[0][0]>2.5:
            self.recent.popleft()

    def observe(self,now,source,obs):
        self.advance(now)
        if source not in (0,1) or obs.token is None or not 0.<=now-obs.epoch<=6.:
            raise ValueError('invalid receipt')
        if len(self.cache)>=256 and obs.token not in self.cache:
            raise ValueError('too many receipts')
        _,pair = self.cache.setdefault(obs.token,(now,[None,None]))
        if pair[source] is not None:
            if pair[source]!=obs:
                raise ValueError('conflicting timestamp')
            return
        pair[source] = obs
        if all(pair):
            self.recent.append((now,pair[0].epoch-pair[1].epoch))

    def choose(self,now,token):
        self.advance(now)
        if token not in self.cache:
            return None
        _,pair = self.cache[token]
        if self.mode in ('a','b'):
            return pair[int(self.mode=='b')]
        if not all(pair):
            if self.mode=='paired':
                return None
            if self.mode=='prefer' and self.recent:
                skew = median(s for _,s in self.recent)
                if abs(skew)>.09:
                    return pair[int(skew>0.)]
        return min((obs for obs in pair if obs is not None),key=lambda x:x.epoch)


def dispatch(scene,events,mode):
    """Event kinds 0,1,2 are receiver A, receiver B and API respectively."""
    clock = Receipts(mode)
    bridge = Bridge('key' if mode=='direct' else 'key_carry')
    selected,seen,direct = {},set(),0
    for now,kind,ref,obs in events:
        if now>scene[2][0]['t']+16.:
            break
        if kind in (0,1):
            clock.observe(now,kind,obs)
            continue
        if kind!=2:
            raise ValueError('unknown input')
        if ref in seen:
            continue
        seen.add(ref)
        chosen = clock.choose(now,obs.token)
        # Only one timestamp per opaque token may reach the existing join.
        # An older snapshot cannot be revised using a newly arrived receipt.
        bridge.matcher.recent.clear()
        if chosen is not None and now-chosen.epoch<=6.:
            bridge.observe(now,chosen)
        for key,t,due,exact in bridge.report(ref,now,float(scene[7][ref]),obs):
            selected[key] = t,due
            direct += int(exact)
    return selected,direct
