"""Offline JSONL replay for two keyed receipt clocks, one camera and one 1 Hz API."""
import argparse
from heapq import heappush,heappop
import json
from pathlib import Path
import sys

from .arrival import lines,seconds
from .epoch_shift import normalize_report
from .position_bridge import Bridge
from .position_stream import observation
from .receiver_stream import example
from .revision_stream import Review
from .twin_clock import Receipts
from .twin_window import HOLDS


class Dual:
    """One target, in order of delivery. Use ticks to release a held report."""
    def __init__(self,target,window='unique'):
        self.target = target
        self.hold = HOLDS[window]
        self.clock = Receipts('prefer')
        self.bridge = Bridge('key_carry')
        self.pending = []
        self.reports = {}
        self.emitted = {}
        self.log = self.bridge.matcher.log

    def flush(self,now):
        while self.pending and self.pending[0][0]<=now:
            due,t,arrival,payload,obs = heappop(self.pending)
            if now-t>3.:
                self.log['late'] += 1
                continue
            if obs.token in self.emitted:
                self.log['repeated_token'] += 1
                continue
            chosen = self.clock.choose(now,obs.token)
            self.bridge.matcher.recent.clear()
            if chosen is not None and now-chosen.epoch<=6.:
                self.bridge.observe(now,chosen)
            for _,stamp,_,direct in self.bridge.report(t,now,t,obs):
                self.emitted[obs.token] = now
                row = {k:v for k,v in payload.items() if k not in (
                    'seen_pos','matched_position_t','position_token','join_velocity_enu_mps')}
                row['position_t'] = stamp
                self.log['emitted'] += 1
                yield dict(kind='report',arrival_s=now,data=row,
                           timing=dict(direct=direct,input_s=arrival,eligible_s=due,
                                       declared_s=obs.epoch,hold_s=self.hold))

    def run(self,events):
        for event in events:
            now = seconds(event['arrival_s'])
            self.clock.advance(now)
            self.emitted = {k:t for k,t in self.emitted.items() if now-t<=6.}
            self.reports = {k:v for k,v in self.reports.items() if now-k<=6.}
            kind = event['kind']
            if kind not in ('frame','tick','report','position_receipt'):
                raise ValueError('invalid event type')
            data = event.get('data',{})
            if kind=='position_receipt':
                if data['id']==self.target:
                    source = data['receiver']
                    if source not in ('a','b'):
                        raise ValueError('expected receiver a or b')
                    obs = observation(data,data['capture_s'])
                    self.clock.observe(now,int(source=='b'),obs)
                # Accept both receipts at equal time before a tick or API.
                continue
            if kind=='report' and data['id']==self.target:
                payload = normalize_report(data)
                t = seconds(payload['t'])
                if not payload.get('position_valid',True):
                    self.log['invalid_position'] += 1
                elif not 0.<=now-t<=3.:
                    self.log['invalid_time'] += 1
                elif t in self.reports:
                    if self.reports[t]!=payload:
                        raise ValueError('conflicting snapshot')
                    self.log['duplicate'] += 1
                else:
                    if len(self.reports)>=64:
                        raise ValueError('too many reports for a 1 Hz target')
                    obs = observation(payload,payload['position_t'])
                    if obs.token is None:
                        raise ValueError('snapshot requires a position token')
                    self.reports[t] = dict(payload)
                    heappush(self.pending,(max(t+self.hold,now),t,now,dict(payload),obs))
            yield from self.flush(now)
            if kind in ('frame','tick'):
                yield event


def demo(label,case,echo=False):
    """An illustrative pair. A shares API lag. B is independent or a copy."""
    events = []
    for source,fault in [('a','shared'),('b','shared' if echo else 'normal')]:
        for event in example(label,case,fault):
            kind = event['kind']
            if kind in ('frame','tick'):
                if source=='a':
                    events.append(event)
                continue
            data = dict(event['data'])
            data['position_token'] = int(data.pop('position_key').split('-')[-1])
            if kind=='position_tag':
                events.append(dict(kind='position_receipt',arrival_s=event['arrival_s'],
                                   data=dict(receiver=source,capture_s=data['ingress_s']-.003,
                                             id='DEMO',position_token=data['position_token'])))
            elif source=='a':
                events.append(dict(event,data=data))
    priority = ('position_receipt','report','frame','tick')
    return sorted(events,key=lambda e:(e['arrival_s'],priority.index(e['kind'])))


class Joined:
    @staticmethod
    def run(events):
        return iter(events)


def review(adapter,events,age_fit=False):
    reader = Review(adapter.target)
    reader.adapter = Joined()
    if age_fit:
        from .age_sparse import diagnose
        from .velocity_tapes import Capture,history
        reader.agent = reader.reader.monitor = Capture()
    for result in reader.run(adapter.run(events)):
        sample = reader.agent.at(result['horizon_s'])
        out = dict(id=adapter.target,horizon_s=result['horizon_s'],
                   first_decision_s=result['first_decision_s'],emitted_s=result['emitted_s'],
                   available_s=sample['available_s'],n=sample['n'],along_m=sample['estimate_m'])
        if age_fit:
            out['age_fit'] = diagnose(reader.agent.initial,sample,history(reader.agent))
        yield out


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--window',choices=HOLDS,default='unique')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--joined',action='store_true')
    mode.add_argument('--age-fit',action='store_true',help='include experimental sparse camera fit margins')
    p.add_argument('--id')
    p.add_argument('--echo',action='store_true')
    src = p.add_mutually_exclusive_group()
    src.add_argument('--demo',nargs=2,metavar=('CLIP','CASE'))
    src.add_argument('--events',type=Path)
    args = p.parse_args()
    if not args.demo and (not args.id or args.echo):
        p.error('supply --id for file or stdin replay. --echo is for the demo only')
    adapter = Dual('DEMO' if args.demo else args.id,args.window)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as f:
        events = demo(*args.demo,args.echo) if args.demo else lines(f)
        for r in adapter.run(events) if args.joined else review(adapter,events,args.age_fit):
            print(json.dumps(r,allow_nan=False),flush=True)
    print(json.dumps(dict(counts=adapter.log,pending=len(adapter.pending))),file=sys.stderr)
