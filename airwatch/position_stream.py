"""Offline one-target replay of asynchronous position receipts and API snapshots."""
import argparse
import json
from pathlib import Path
import sys

from .arrival import lines,seconds
from .epoch_shift import normalize_report
from .position_bridge import Bridge,MODES
from .position_join import STRATEGIES,Match,Observation,vector_tag
from .receiver_stream import example,inspect_rays

OPTIONS = (*STRATEGIES,*(m for m in MODES if '_' in m))


def observation(row,t):
    token = row.get('position_token')
    if token is not None and (type(token)!=int or not 0<=token<2**63):
        raise ValueError('expected a nonnegative integer token')
    aux = row.get('join_velocity_enu_mps')
    if aux is not None:
        aux = vector_tag(tuple(seconds(v) for v in aux))
    return Observation(seconds(t),aux,token)


class Adapter:
    """Join only by timing and the configured independent auxiliary fields."""
    def __init__(self,target,mode):
        self.target = target
        self.mode = mode
        self.bridge = Bridge(mode) if '_' in mode else None
        self.matcher = self.bridge.matcher if self.bridge else Match(mode)
        self.reports = {}
        self.held = {}

    def run(self,events):
        for event in events:
            now = seconds(event['arrival_s'])
            kind = event['kind']
            if self.bridge:
                self.bridge.expire(now,kind=='tick')
                if self.bridge.pending is None:
                    self.held.clear()
            else:
                self.matcher.advance(now)
            if kind in ('frame','tick'):
                yield event
                continue
            if kind not in ('report','position_receipt'):
                raise ValueError('unknown input')
            row = event['data']
            if row['id']!=self.target:
                continue
            if kind=='position_receipt':
                self.matcher.observe(now,observation(row,row['capture_s']))
                continue
            payload = normalize_report(row)
            if not payload.get('position_valid',True):
                self.matcher.log['invalid_position'] += 1
                continue
            stamp = seconds(payload['t'])
            obs = observation(payload,payload['position_t'])
            self.reports = {k:v for k,v in self.reports.items() if now-k<=6.}
            if stamp in self.reports:
                if self.reports[stamp]!=payload:
                    raise ValueError('conflicting duplicate snapshot')
                self.matcher.log['duplicate_report'] += 1
                continue
            if not 0.<=now-stamp<=3.:
                self.matcher.log['late'] += 1
                continue
            if len(self.reports)>=64:
                raise ValueError('too many snapshots for a 1 Hz target')
            self.reports[stamp] = dict(payload)
            self.held[stamp] = now,payload
            if self.bridge:
                releases = self.bridge.report(stamp,now,stamp,obs)
            else:
                t = self.matcher.choose(now,stamp,obs)
                releases = [] if t is None or now-t>3. else [(stamp,t,now,self.mode!='declared')]
            for ref,t,due,direct in releases:
                arrival,data = self.held[ref]
                out = {k:v for k,v in data.items() if k not in (
                    'seen_pos','matched_position_t','position_token','join_velocity_enu_mps')}
                out['position_t'] = t
                self.matcher.log['emitted'] += 1
                yield dict(kind='report',arrival_s=due,data=out,
                           timing=dict(direct=direct,declared_s=data['position_t'],
                                       input_s=arrival,mode=self.mode))
            keep = self.bridge.pending if self.bridge else None
            self.held = {keep.ref:self.held[keep.ref]} if keep else {}


def tape(label,case):
    """Illustrate the event contract on bundled data with no external receiver."""
    rows = example(label,case)
    tags = {e['data']['position_key']:e['data']['velocity_enu_mps'] for e in rows if e['kind']=='report'}
    for e in rows:
        if e['kind'] not in ('report','position_tag'):
            yield e
            continue
        row = dict(e['data'])
        key = row.pop('position_key')
        if key not in tags:
            continue
        info = dict(position_token=int(key.split('-')[-1]),join_velocity_enu_mps=tags[key])
        if e['kind']=='report':
            yield dict(e,data=dict(row,**info))
        else:
            yield dict(kind='position_receipt',arrival_s=e['arrival_s'],
                       data=dict(id='DEMO',capture_s=row['ingress_s']-.003,**info))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--id')
    parser.add_argument('--events',type=Path)
    parser.add_argument('--mode',choices=OPTIONS,default='key')
    parser.add_argument('--example',nargs=2,metavar=('CLIP','CASE'))
    parser.add_argument('--joined',action='store_true')
    a = parser.parse_args()
    if a.example:
        for r in tape(*a.example):
            print(json.dumps(r,allow_nan=False))
    else:
        if not a.id:
            parser.error('expected --id for a single target')
        adapter = Adapter(a.id,a.mode)
        with a.events.open(encoding='utf-8-sig') if a.events else sys.stdin as src:
            joined = adapter.run(lines(src))
            for r in (joined if a.joined else inspect_rays(a.id,joined,True)):
                print(json.dumps(r,allow_nan=False),flush=True)
        print(json.dumps(dict(counts=adapter.matcher.log,pending=len(adapter.held))),file=sys.stderr)
