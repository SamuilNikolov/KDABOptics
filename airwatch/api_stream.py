"""Replay the extended trigger and corrected first estimates on 1 Hz API snapshots."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

import numpy as np

from . import api_amount as estimate
from . import api_hidden as model
from . import blind_direction as old
from .arrival import lines,seconds
from .blind_stream import Replay as Parent,demo
from .epoch_shift import HISTORY,normalize_report
from .freshness import decode
from .history_floor import lower
from .rebound import FEATURES,POLICIES,fit
from .rebound_trials import FIELDS


class First:
    def __init__(self):
        self.history = deque(maxlen=HISTORY)
        self.issued = False
        self.weights = old.sources()[0]
        self.cut = old.validate(json.loads(old.MODEL.read_text()))['cuts']['extended']['fit_pair']
        self.amount = estimate.validate(json.loads(estimate.MODEL.read_text()))

    def push(self,observation):
        row = np.asarray(observation,float)
        if (row.shape!=(len(FIELDS),) or not np.isfinite(row).all()
                or row[0] not in (0.,1.) or row[1] not in (0.,1.)):
            raise ValueError('invalid linked observation')
        if self.issued:
            return None
        if not row[0] or row[1]:
            self.history.clear()
        if not row[0]:
            return None
        if self.history and row[2]<=self.history[-1][2]:
            raise ValueError('out of order optical match')
        self.history.append(tuple(row))
        n = len(self.history)
        if n<4:
            return None
        rows = np.asarray(self.history)
        ns = np.array([n])
        x = np.zeros((n,len(POLICIES),len(FEATURES)))
        latest = fit(rows) if n>=5 else None
        if latest is not None:
            x[-1] = latest.astype('<f4')
        q = model.band.inputs(rows,x,ns)
        part = dict(model.band.base.components(q['base'],self.weights))['fit_pair']
        floor = lower(part,self.cut)[-1:]
        if abs(floor[0])<=10.:
            return None
        f = model.transport.features(rows,ns)
        z = np.column_stack((q['features'][-1:],f['x'][-1:],floor,q['pair'][-1:],
                             f['endpoint'][-1:]))
        obs = dict(x=z,pair=q['pair'][-1:],level=f['level'][-1:],floor=floor,
                   speed=f['speed'][-1:],prior_scale=q['unit'][-1:],
                   unit=np.hypot(f['unit'][-1:],.9*f['speed'][-1:]))
        points = {k:float(v[0]) for k,v in estimate.estimates(obs,self.amount)}
        self.issued = True
        return dict(direction='ahead' if floor[0]>0 else 'behind',
                    signed_lower_m=float(floor[0]),estimates_m=points,linked_fixes=n)


class Replay(Parent):
    """Accept only API position ages or explicit comparison times. No extra clocks."""
    def __init__(self,target):
        super().__init__(target)
        self.rule = First()
        self.newest = -np.inf
        self.epochs = set()
        self.payloads = set()

    def run(self,events):
        def filtered():
            for event in events:
                if event['kind']=='report' and event['data']['id']==self.target:
                    row = normalize_report(event['data'])
                    if 'position_t' not in row:
                        if 'seen_pos' in row and not row.get('position_valid',True):
                            yield dict(event,data=dict(row,id=None))
                            continue
                        raise ValueError('supply position_t or seen_pos')
                    fix = decode(row,seconds(event['arrival_s']),.6)
                    payload = fix.point,fix.speed
                    skip = (row['t']<=self.newest or fix.arrival-fix.t>3.
                            or fix.t in self.epochs or payload in self.payloads)
                    self.newest = max(self.newest,row['t'])
                    if skip:
                        # Retain the report arrival as a non-inclusive processing tick.
                        yield dict(event,data=dict(row,id=None))
                        continue
                    if len(self.epochs)>=128:
                        raise ValueError('expected a single short 1 Hz episode')
                    self.epochs.add(fix.t)
                    self.payloads.add(payload)
                yield event
        yield from super().run(filtered())


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--demo',type=float)
    src.add_argument('--events',type=Path)
    p.add_argument('--id')
    a = p.parse_args()
    if a.events and not a.id:
        p.error('supply --id for local recordings')
    replay = Replay(a.id if a.events else 'DEMO')
    def emit(events):
        for outcome in replay.run(events):
            print(json.dumps(outcome,allow_nan=False),flush=True)
        if not replay.rule.issued:
            print(json.dumps(dict(kind='no_candidate',pending=len(replay.pending))))
    if a.demo is not None:
        emit(demo(a.demo))
    elif str(a.events)=='-':
        emit(lines(sys.stdin))
    else:
        with a.events.open(encoding='utf-8-sig') as f:
            emit(lines(f))
