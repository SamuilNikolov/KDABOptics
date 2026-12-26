"""Hold a 1 Hz snapshot briefly for a slower witness and audit local coverage."""
from math import isfinite

from .position_bridge import Bridge
from .twin_clock import Receipts

HOLDS = {'unique':0.,'short':.55,'long':1.}
RADII = (1.,1.5,2.)


def release_order(events,snapshots,hold):
    """Fixed eligibility time based on polling epoch. A later API stays late."""
    if not 0.<=hold<=1.:
        raise ValueError('unsupported hold')
    queue = []
    for arrived,kind,i,obs in events:
        if kind==2:
            arrived = max(arrived,float(snapshots[i])+hold)
        elif kind not in (0,1):
            raise ValueError('invalid observation type')
        queue.append((arrived,kind,i,obs))
    yield from sorted(queue,key=lambda x:x[:2])


def select(events,snapshots,end,hold):
    clock = Receipts('prefer')
    bridge = Bridge('key_carry')
    result,paired,released,seen = {},[],{},set()
    direct,duplicates = 0,0
    for now,kind,i,obs in release_order(events,snapshots,hold):
        if now>end:
            break
        if kind<2:
            clock.observe(now,kind,obs)
            pair = clock.cache[obs.token][1]
            if all(pair):
                paired.append((now,min(a.epoch for a in pair)))
            continue
        if i in seen:
            continue
        seen.add(i)
        if obs.token is None:
            raise ValueError('require per-update keys')
        released = {k:t for k,t in released.items() if now-t<=6.}
        if obs.token in released:
            duplicates += 1
            continue
        chosen = clock.choose(now,obs.token)
        bridge.matcher.recent.clear()
        if chosen is not None and now-chosen.epoch<=6.:
            bridge.observe(now,chosen)
        for ref,t,due,exact in bridge.report(i,now,float(snapshots[i]),obs):
            result[ref] = t,due
            direct += int(exact)
            released[obs.token] = now
    return result,direct,duplicates,paired


def radius(paired,now,left,right):
    """Time needed to find one paired emission on each side of a boundary.

    Only observations delivered by the first decision can contribute. A
    timestamp inside the split interval does not certify either endpoint.
    """
    if not all(isfinite(x) for x in (now,left,right)) or not left<right<=now:
        raise ValueError('invalid decision boundary')
    times = [t for delivered,t in paired if delivered<=now]
    before = [left-t for t in times if t<=left]
    after = [t-right for t in times if t>=right]
    return max(min(before),min(after)) if before and after else None
