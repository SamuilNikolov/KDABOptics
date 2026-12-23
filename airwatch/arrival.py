"""Time-order a local mixed JSONL feed before the existing optical integrity check.

A producer supplies measurement time and receiver arrival time on one clock.
Use ticks for live deadlines. No sockets or wall-clock sleeps are needed for
deterministic replay. Nothing here synthesizes missing reports.
"""
import argparse
from collections import Counter
from heapq import heappush,heappop
import json
import math
from pathlib import Path
import sys

from .integrity import Feed,stream


def seconds(value):
    if type(value) not in (int,float) or not math.isfinite(value):
        raise ValueError('expected finite timestamp in seconds')
    return float(value)


class ArrivalQueue:
    """A bounded, event-time buffer. Consume the frames lazily with its attached Feed."""
    def __init__(self,hold_s=.25,capacity=4096):
        self.hold = seconds(hold_s)
        if not 0<=self.hold<=5 or type(capacity) is not int or not 1<=capacity<=65536:
            raise ValueError('invalid reorder bounds')
        self.capacity = capacity
        self.feed = Feed(bounded=True)
        self.pending = {}
        self.heap = []
        self.counts = Counter()
        self.last = self.tick = -math.inf
        self.closed = False
        self.latest = {}

    def add(self,kind,data,arrival):
        if kind not in ('report','frame') or not isinstance(data,dict):
            raise ValueError('expected a frame or report object')
        t = seconds(data['t'])
        if t>arrival:
            self.counts[kind+'_future'] += 1
            return
        if self.deadline(t)<arrival or self.deadline(t)<=self.tick:
            self.counts[kind+'_late'] += 1
            return
        if kind=='report':
            # Validate before it can replace a valid packet or occupy buffer space.
            Feed().add(data)
            name = data['id']
            key = (t,0,name)
        else:
            if not isinstance(data['observations'],list):
                raise ValueError('expected optical observations')
            name = ''
            key = (t,1,name)
        if key in self.pending:
            old,first = self.pending[key]
            if old==data:
                self.counts[kind+'_duplicate'] += 1
            elif kind=='report':
                # Do not choose between conflicting positions at the same time.
                self.pending[key] = (dict(id=name,t=t,position_valid=False),first)
                self.counts['report_conflict'] += 1
            else:
                self.pending[key] = (None,first)
                self.counts['frame_conflict'] += 1
            return
        if len(self.heap)>=self.capacity:
            self.counts[kind+'_overflow'] += 1
            return
        if kind=='report' and name not in self.latest and len(self.latest)-int('' in self.latest)>=256:
            self.counts['report_id_overflow'] += 1
            return
        previous = self.latest.get(name,-math.inf)
        if t<previous:
            self.counts[kind+'_reordered'] += 1
        self.latest[name] = max(previous,t)
        self.pending[key] = (data,arrival)
        heappush(self.heap,key)

    def deadline(self,t):
        # Normalize sub-nanosecond differences at decimal replay boundaries.
        return max(t,round(t+self.hold,9))

    def release(self,now,inclusive=False,finish=False):
        while self.heap:
            due = self.deadline(self.heap[0][0])
            if not finish and (due>now or (due==now and not inclusive)):
                break
            key = heappop(self.heap)
            row,arrival = self.pending.pop(key)
            if row is None:
                continue
            if key[1]==0:
                self.feed.add(row)
                self.counts['reports_released'] += 1
                continue
            self.counts['frames_released'] += 1
            # For a live stream, an idle source may wake well after the scheduled
            # deadline. At replay EOF, explicitly mark simulated clock advancement.
            decision = max(due,now)
            yield dict(row,delivery=dict(arrival_s=arrival,deadline_s=due,decision_s=decision,
                       latency_s=decision-key[0],simulated_flush=bool(finish and due>now),
                       counts=dict(self.counts)))

    def frames(self,events):
        if self.closed:
            raise ValueError('cannot resume a closed stream')
        for event in events:
            now = seconds(event['arrival_s'])
            if now<self.last:
                raise ValueError('arrival times must be nondecreasing')
            self.last = now
            kind = event['kind']
            if kind=='tick':
                self.tick = now
                yield from self.release(now,inclusive=True)
                continue
            # Entries at exactly the deadline remain eligible up to the tick.
            yield from self.release(now)
            self.add(kind,event['data'],now)
        self.closed = True
        yield from self.release(self.last,finish=True)


def compare(events,queue,report_hz=5,trusted_until=None):
    # Keep this lazy. Materializing the full frame list before the comparison
    # could evict old reports from the bounded feed in long recordings.
    yield from stream(queue.frames(events),queue.feed,report_hz=report_hz,trusted_until=trusted_until)


def lines(source):
    for line in source:
        if line.strip():
            yield json.loads(line)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--events',type=Path,help='ordered JSONL arrival events, default stdin')
    parser.add_argument('--hold-ms',type=int,default=250)
    parser.add_argument('--report-hz',type=int,choices=(1,2,5,10),default=5)
    parser.add_argument('--trusted-until',type=float)
    args = parser.parse_args()
    queue = ArrivalQueue(args.hold_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as source:
        for row in compare(lines(source),queue,args.report_hz,args.trusted_until):
            print(json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)
    print(json.dumps(dict(queue.counts),sort_keys=True),file=sys.stderr)


if __name__=='__main__':
    main()
