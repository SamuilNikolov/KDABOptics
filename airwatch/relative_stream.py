"""Offline 1 Hz first-change replay with optional independent sample counters."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys

import numpy as np

from . import counter_clock as pair
from . import relative_clock as model
from .arrival import lines,seconds
from .freshness import Stream,decode
from .ray_path import PathMonitor
from .rebound_trials import FIELDS,observed
from .tag_stream import demo as straight


class First:
    """At most two linked observations and one first candidate per short sequence."""
    def __init__(self,method='veto',spec=None):
        if method not in pair.METHODS:
            raise ValueError('invalid counter rule')
        self.spec = model.validate(json.loads(model.MODEL.read_text()) if spec is None else spec)
        self.method = method
        self.previous = None
        self.issued = False

    def push(self,observation,primary=None,counter=None):
        row = np.array(observation,float)
        if (row.shape!=(len(FIELDS),) or not np.isfinite(row).all()
                or row[0] not in (0.,1.) or row[1] not in (0.,1.)):
            raise ValueError('invalid linked row')
        if self.issued:
            return None
        if not row[0] or row[1]:
            self.previous = None
        if not row[0]:
            return None
        tags = [np.nan if t is None else seconds(float(t) if isinstance(t,np.floating) else t)
                for t in (primary,counter)]
        old = self.previous
        if old is not None and row[2]<=old[0][2]:
            raise ValueError('non-increasing release')
        self.previous = row,tags
        if old is None:
            return None
        a,b = np.asarray([old[1],tags]).T
        if self.method in ('strict','veto','loose') and not pair.agreement(
                a,b,pair.THRESHOLDS[self.method])[1]:
            return None
        values = pair.paired(np.array([old[0],row]),np.array([2]),a,b,self.spec)
        _,_,z,d = next(item for item in values if item[0]==self.method)
        if z[1]<=self.spec['cuts']['nominal']['learn']:
            return None
        self.issued = True
        return dict(kind='first_candidate',direction='ahead' if d[1]>0 else 'behind',
                    estimate_m=float(d[1]),method=self.method)


class Replay(Stream):
    def __init__(self,target,method='veto'):
        super().__init__(target,1,.6)
        self.monitor = PathMonitor()
        self.rule = First(method)
        self.tags = {}
        self.tokens = {}
        self.origin = None

    def release(self,now,inclusive):
        for row in super().release(now,inclusive):
            tags = self.tags.pop(row['t'])
            if self.origin is None:
                self.origin = now
            if now-self.origin>16.:
                raise ValueError('use a single short episode')
            observation = observed(self.monitor,self.origin)
            candidate = self.rule.push(observation,*tags)
            if candidate is not None:
                yield dict(candidate,comparison_s=row['t'],decision_s=now,
                           exposure_s=self.origin+observation[9])

    def run(self,events):
        for event in events:
            if event['kind']!='report':
                yield from super().run([event])
                continue
            now = seconds(event['arrival_s'])
            if now<self.now:
                raise ValueError('out of order arrivals')
            self.now = now
            yield from self.release(now,False)
            row = event['data']
            if row['id']!=self.target:
                continue
            if 'position_t' not in row or 'seen_pos' in row:
                raise ValueError('supply an explicit comparison epoch')
            token = row.get('position_token')
            if type(token)!=int or not 0<=token<2**63:
                raise ValueError('invalid position token')
            fix = decode(row,now,self.uncertainty)
            # Optional velocity metadata shares the comparison timebase.
            # Neither of the two free-running sample clocks uses that origin.
            if 'velocity_t' in row:
                vt = seconds(row['velocity_t'])
                if vt>row['t']:
                    raise ValueError('velocity after snapshot')
                if abs(vt-fix.t)>.5:
                    fix = replace(fix,speed=None)
            tags = tuple(None if row.get(k) is None else seconds(row[k])
                         for k in ('position_sample_s','sample_counter_s'))
            signature = fix.t,fix.point,fix.speed,fix.uncertainty,tags
            if token in self.tokens:
                if signature!=self.tokens[token]:
                    raise ValueError('conflicting position token')
                continue
            if len(self.tokens)>=128 or fix.t in self.pending:
                raise ValueError('too many reports or ambiguous comparison time')
            self.tokens[token] = signature
            self.queue(fix)
            if fix.t in self.pending:
                self.tags[fix.t] = tags


def demo(amount,fault='none'):
    """0.8 s extra delay at 55 m/s. A +44 m shift cancels it."""
    from sitegeo import enu,llh
    if not np.isfinite(amount) or abs(amount)>120. or fault not in ('none','primary','both'):
        raise ValueError('invalid synthetic case')
    rng = np.random.default_rng(951)
    for event in straight(0.):
        if event['kind']=='report':
            row = event['data']
            changed = row['position_token']>=7
            sample = row['position_t']-(1. if changed else .2)
            row['sample_counter_s'] = 120.+sample+rng.normal(0.,.035)
            if changed:
                p = enu(row['lon'],row['lat'],row['h'])
                row['lon'],row['lat'],row['h'] = llh(p+np.array([amount,0.,0.])).tolist()
                if fault!='none':
                    row['position_sample_s'] -= .9
                if fault=='both':
                    row['sample_counter_s'] -= .9
        yield event


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--demo',type=float)
    src.add_argument('--events',type=Path)
    p.add_argument('--id')
    p.add_argument('--method',choices=pair.METHODS,default='veto')
    p.add_argument('--fault',choices=('none','primary','both'),default='none')
    a = p.parse_args()
    if a.events and (not a.id or a.fault!='none'):
        p.error('use --id for recorded events and reserve faults for demonstrations')
    replay = Replay(a.id if a.events else 'DEMO',a.method)
    def emit(events):
        for result in replay.run(events):
            print(json.dumps(result,allow_nan=False))
        if not replay.rule.issued:
            print(json.dumps(dict(kind='no_candidate',pending=len(replay.pending))))
    if a.demo is not None:
        emit(demo(a.demo,a.fault))
    elif str(a.events)=='-':
        emit(lines(sys.stdin))
    else:
        with a.events.open(encoding='utf-8-sig') as f:
            emit(lines(f))
