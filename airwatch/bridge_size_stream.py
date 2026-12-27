"""First-alert backward amount and uncertainty from a local optical and 1 Hz replay."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

import numpy as np

from . import backward_stream as previous
from . import bridge_size as model
from .arrival import lines


class First:
    def __init__(self,policy='expanded',band='envelope',*,models=None,spec=None):
        self.cap = model.settings(policy)[-1]
        if band not in model.BANDS+('envelope',):
            raise ValueError('unknown band')
        self.policy,self.band = policy,band
        self.screen,self.reference = model.detectors() if models is None else models
        if spec is None:
            spec = model.validate(json.loads(model.MODEL.read_text()))
        self.weights = spec['fit'][policy]
        self.calibration = spec['calibration'][policy]
        self.history = deque(maxlen=1+max(model.screen.LAGS))
        self.issued = False

    def push(self,observation):
        row = np.asarray(observation,float)
        if (row.shape!=(len(model.study.FIELDS),) or not np.isfinite(row).all()
                or row[0] not in (0.,1.) or row[1] not in (0.,1.)):
            raise ValueError('invalid linked observation')
        if self.issued:
            return None
        if not row[0] or row[1]:
            self.history.clear()
        if not row[0]:
            return None
        if self.history and row[2]<=self.history[-1][2]:
            raise ValueError('non-increasing comparison time')
        self.history.append(tuple(row))
        if len(self.history)<2:
            return None
        rows = np.asarray(self.history)
        q = model.screen.prior.api.transport.features(rows,np.array([len(rows)]))
        if not q['valid'][-1]:
            return None
        last = {k:v[-1:] for k,v in q.items()}
        ahead,forward = model.screen.front(last,self.reference)
        if ahead[0]:
            self.issued = True
            return dict(direction='ahead',estimate_m=float(forward[0]),interval_m=None,
                        policy=self.policy,linked_fixes=len(rows))
        if last['level'][0]+self.cap*last['speed'][0]>= -10.:
            return None
        x = model.screen.motion(rows,q)[-1:]
        score,motion = model.screen.infer(x,self.screen['weights']['mixed']['motion'])
        if not model.backward(last,score,self.policy,self.screen)[0]:
            return None
        f = model.features(last,motion,self.cap)
        f['design'] = np.column_stack((x,f['extra']))
        result = self.resolve(f)
        self.issued = True
        return result

    def resolve(self,f):
        points,width = model.estimates(f,self.weights)
        value = points['projected']
        if self.band=='envelope':
            lo,hi = model.envelope(f,value,width,self.calibration)
        else:
            _,lo,hi = next(row for row in model.intervals(
                f,'projected',value,width,self.calibration) if row[0]==self.band)
        return dict(direction='behind' if hi[0]< -10. else 'unresolved',
                    estimate_m=float(value[0]),interval_m=[float(lo[0]),float(hi[0])],
                    policy=self.policy,band=self.band,linked_fixes=len(self.history),
                    alternatives_m={k:float(v[0]) for k,v in points.items() if k!='projected'})


class Replay(previous.source.Replay):
    def __init__(self,target,policy='expanded',band='envelope'):
        super().__init__(target)
        self.rule = First(policy,band)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--demo',type=float)
    src.add_argument('--events',type=Path)
    p.add_argument('--delay',type=float,help='additional seconds of hidden age in the demo')
    p.add_argument('--policy',choices=model.POLICIES,default='expanded')
    p.add_argument('--band',choices=model.BANDS+('envelope',),default='envelope')
    p.add_argument('--id')
    a = p.parse_args()
    if a.events and (not a.id or a.delay is not None):
        p.error('supply --id and omit --delay with recordings')
    replay = Replay(a.id if a.events else 'DEMO',a.policy,a.band)
    def emit(events):
        for result in replay.run(events):
            print(json.dumps(result,allow_nan=False),flush=True)
        if not replay.rule.issued:
            print(json.dumps(dict(kind='no_candidate',pending=len(replay.pending))))
    if a.demo is not None:
        emit(previous.demo(a.demo,.8 if a.delay is None else a.delay))
    elif str(a.events)=='-':
        emit(lines(sys.stdin))
    else:
        with a.events.open(encoding='utf-8-sig') as f:
            emit(lines(f))
