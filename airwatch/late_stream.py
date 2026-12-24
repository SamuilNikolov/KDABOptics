"""Replay mixed frames, 1 Hz reports, independent timing tags and deadline ticks."""
import argparse
import json
from pathlib import Path
import sys

from .arrival import lines,seconds
from .epoch_bias import reader
from .epoch_demo import CASES,CLIPS,load
from .epoch_shift import normalize_report
from .late_clock import DelayedClock,HOLDS,Report
from .witness_stream import demo_tape


class Join:
    """Each instance consumes one target on one ordered arrival clock."""
    def __init__(self,target,mode):
        self.target = target
        self.clock = DelayedClock(mode)
        self.payloads = {}
        self.seen = {}

    def release(self,now,inclusive):
        for item in self.clock.release(now,inclusive):
            r = item.report
            row = self.payloads.pop(r.key)
            if item.epoch is None:
                continue
            data = {k:v for k,v in row.items() if k not in ('seen_pos','matched_position_t')}
            data['position_t'] = item.epoch
            yield dict(kind='report',arrival_s=item.released,data=data,
                       timing=dict(input_s=r.arrival,declared_s=r.declared,matched=item.matched,
                                   width_s=item.width,support=item.support))

    def ingest_tag(self,key,row,now):
        self.clock.tag(key,seconds(row['position_t']),now)

    def run(self,source):
        for e in source:
            now = seconds(e['arrival_s'])
            kind = e['kind']
            yield from self.release(now,kind=='tick')
            if kind in ('frame','tick'):
                yield e
                continue
            if kind not in ('report','position_tag'):
                raise ValueError('unknown event kind')
            row = e['data']
            if row['id']!=self.target:
                continue
            key = row['position_key']
            if kind=='position_tag':
                self.ingest_tag(key,row,now)
                continue
            data = normalize_report(row)
            if not data.get('position_valid',True):
                self.clock.counts['invalid_position'] += 1
                continue
            r = Report(key,seconds(data['t']),seconds(data['position_t']),now)
            self.clock.report(r)
            self.seen = {k:v for k,v in self.seen.items() if k in self.clock.reports}
            if key in self.seen and data!=self.seen[key]:
                raise ValueError('same key, conflicting report payload')
            if key in self.clock.reports:
                self.seen[key] = dict(data)
            if key in self.clock.pending:
                self.payloads[key] = dict(data)
        # A recording cutoff is real. Do not synthesize future time after EOF.


def demo_events(label,case):
    item = load(label)
    keys = {}
    result = []
    for e in demo_tape(item,case):
        if e['kind']!='report':
            result.append(e)
            continue
        data = dict(e['data'])
        t = data['t']
        tag = data.pop('matched_position_t')
        if t not in keys:
            number = len(keys)
            keys[t] = f'example-{number}'
            # Deterministic delivery, including late and missing side records.
            if number%7!=2:
                ready = t+(.94 if number%4==1 else .37)
                result.append(dict(kind='position_tag',arrival_s=ready,
                                   data=dict(id='DEMO',position_key=keys[t],position_t=tag)))
        data['position_key'] = keys[t]
        result.append(dict(e,data=data))
    result.append(dict(kind='tick',arrival_s=item['end_s']))
    return sorted((e for e in result if e['arrival_s']<=item['end_s']),
                  key=lambda e:(e['arrival_s'],e['kind']=='tick'))


def demo():
    for label in CLIPS:
        for case in ('hidden','cancellation','combined'):
            tape = demo_events(label,case)
            for policy in ('declared','smooth_wait','filter_wait'):
                join = Join('DEMO',policy)
                hits = list(reader('DEMO').run(join.run(tape)))
                first = next((r for r in hits if r['image_checked']),None)
                yield dict(clip=label,case=case,policy=policy,released=len(hits),
                           first_m=round(first['change']['estimate_m'],2) if first else None,
                           late=join.clock.counts['late'])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--demo',action='store_true')
    p.add_argument('--example',nargs=2,metavar=('CLIP','CASE'))
    p.add_argument('--events',type=Path)
    p.add_argument('--id')
    p.add_argument('--mode',choices=HOLDS,default='filter_wait')
    p.add_argument('--joined',action='store_true',help='emit retimed events instead of camera results')
    args = p.parse_args()
    if args.demo:
        for r in demo():
            print(json.dumps(r,allow_nan=False))
    elif args.example:
        if args.example[0] not in CLIPS or args.example[1] not in CASES:
            p.error('unknown example')
        for e in demo_events(*args.example):
            print(json.dumps(e,allow_nan=False))
    else:
        if not args.id:
            p.error('expected a target --id')
        adapter = Join(args.id,args.mode)
        with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as src:
            joined = adapter.run(lines(src))
            for r in (joined if args.joined else reader(args.id).run(joined)):
                print(json.dumps(r,allow_nan=False),flush=True)
        print(json.dumps(dict(counts=adapter.clock.counts,pending=len(adapter.clock.pending))),file=sys.stderr)
