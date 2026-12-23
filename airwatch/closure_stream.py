"""Local 5 Hz consistency diagnostics. No visual validation is inferred from feed closure."""
import argparse
import json
from math import hypot
from pathlib import Path
import sys

from .arrival import ArrivalQueue,lines,seconds
from .kinematic_closure import History,LIMITS
from .rate_stream import RateFeed


def stream(events,queue,target):
    """Emit target packets even if the stream has no optical observations."""
    if (not isinstance(target,str) or not 0<len(target)<=80 or queue.pending or queue.feed.stamps or queue.closed):
        raise ValueError('expected a target and unused arrival queue')
    feed = queue.feed = RateFeed(target)
    history = History()
    def drain(now,finish=False):
        while feed.new:
            stamp,point,velocity = feed.new.popleft()
            status = 'invalid_position' if point is None else 'missing_velocity' if velocity is None else 'accumulating'
            decisions = []
            for n,results in history.push(stamp,point,velocity).items():
                entries = {}
                for method,v in results.items():
                    amount = hypot(*v)
                    entries[method] = dict(enu_mps=v.tolist(),norm_mps=amount,exceeds_limit=amount>=LIMITS[n])
                decisions.append(dict(intervals=n,from_s=history.samples[-1-n][0],
                                      limit_mps=LIMITS[n],methods=entries))
            due = queue.deadline(stamp)
            yield dict(id=target,t=stamp,decision_s=max(now,due),simulated_flush=finish and due>now,
                       source='reports_only',status='evaluated' if decisions else status,windows=decisions)
    # Match arrival ordering, but drain released reports even without an exposure.
    for event in events:
        now = seconds(event['arrival_s'])
        if now<queue.last:
            raise ValueError('arrival times must be nondecreasing')
        queue.last = now
        kind = event['kind']
        if kind=='tick':
            queue.tick = now
        for _ in queue.release(now,inclusive=kind=='tick'):
            yield from drain(now)
        yield from drain(now)
        if kind!='tick':
            queue.add(kind,event['data'],now)
    queue.closed = True
    for _ in queue.release(queue.last,finish=True):
        yield from drain(queue.last,True)
    yield from drain(queue.last,True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',type=Path)
    p.add_argument('--id',required=True)
    p.add_argument('--hold-ms',type=int,default=250)
    a = p.parse_args()
    q = ArrivalQueue(a.hold_ms/1000.)
    with a.events.open(encoding='utf-8-sig') if a.events else sys.stdin as src:
        for row in stream(lines(src),q,a.id):
            print(json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)
    print(json.dumps(dict(q.counts),sort_keys=True),file=sys.stderr)
