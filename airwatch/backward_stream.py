"""Single 1 Hz episode with an explicit assumption about extra position age."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

import numpy as np

from . import backward_model as model
from . import api_stream as source
from .arrival import lines


class First:
    def __init__(self,budget='expanded',spec=None,reference=None,*,constrain=False):
        if budget not in model.BUDGETS:
            raise ValueError('unknown age assumption')
        self.budget = budget
        self.name,self.cap = ('short',1.8) if budget=='standard' else ('mixed',2.8)
        if spec is None:
            spec = model.validate(json.loads(model.MODEL.read_text()))
        if reference is None:
            reference = model.prior.validate(json.loads(model.prior.MODEL.read_text()))
        self.reference = reference
        self.weight = spec['weights'][self.name]['motion']
        self.method = 'constrained' if constrain else 'motion'
        self.cut = spec['cuts'][self.name][budget][self.method]
        self.history = deque(maxlen=1+max(model.LAGS))
        self.issued = False

    def push(self,observation):
        row = np.asarray(observation,float)
        if (row.shape!=(len(source.FIELDS),) or not np.isfinite(row).all()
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
        rows = np.array(self.history)
        q = model.prior.api.transport.features(rows,np.array([len(rows)]))
        if not q['valid'][-1]:
            return None
        level = q['level'][-1]
        upper = level+self.cap*q['speed'][-1]
        if level< -10.:
            if self.method=='constrained' and upper>= -10.:
                return None
            x = model.motion(rows,q)[-1:]
            score,point = model.infer(x,self.weight)
            if score[0]<=self.cut:
                return None
        else:
            ahead,point = model.front({k:v[-1:] for k,v in q.items()},self.reference)
            if not ahead[0]:
                return None
        self.issued = True
        return dict(backward_rule=self.method,estimate_m=float(point[0]),
                    direction='behind' if point[0]<0. else 'ahead',
                    age_assumption_s=self.cap,age_only_span_m=[float(level),float(upper)],
                    linked_fixes=len(rows))


class Replay(source.Replay):
    def __init__(self,target,budget='expanded',*,constrain=False):
        super().__init__(target)
        self.rule = First(budget,constrain=constrain)


def demo(amount,extra):
    """Replace the 0.8 s processing step, leaving velocity, camera and delivery alone."""
    from sitegeo import enu,llh
    if not np.isfinite(extra) or not 0.<=extra<=2.8:
        raise ValueError('choose 0 to 2.8 s of extra processing time')
    for event in source.demo(amount):
        if event['kind']=='report' and event['data']['position_t']>=7.:
            data = event['data']
            location = enu(data['lon'],data['lat'],data['h'])
            location += (.8-extra)*np.array(data['velocity_enu_mps'])
            data['lon'],data['lat'],data['h'] = llh(location).tolist()
        yield event


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--demo',type=float)
    src.add_argument('--events',type=Path)
    p.add_argument('--delay',type=float,help='demo only, extra seconds after report seven')
    p.add_argument('--budget',choices=model.BUDGETS,default='expanded')
    p.add_argument('--constrain',action='store_true',help='also require a backward physical margin')
    p.add_argument('--id')
    a = p.parse_args()
    if a.events and (not a.id or a.delay is not None):
        p.error('supply --id and omit --delay with recordings')
    replay = Replay(a.id if a.events else 'DEMO',a.budget,constrain=a.constrain)
    def emit(events):
        for result in replay.run(events):
            print(json.dumps(result,allow_nan=False),flush=True)
        if not replay.rule.issued:
            print(json.dumps(dict(kind='no_candidate',pending=len(replay.pending))))
    if a.demo is not None:
        emit(demo(a.demo,.8 if a.delay is None else a.delay))
    elif str(a.events)=='-':
        emit(lines(sys.stdin))
    else:
        with a.events.open(encoding='utf-8-sig') as f:
            emit(lines(f))
