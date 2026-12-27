"""Offline first-discrepancy replay without a position sampling timestamp."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

import numpy as np

from . import blind_first as first
from .arrival import lines
from .epoch_shift import EpochStream,GAP,HISTORY
from .ray_path import PathMonitor
from .rebound import FEATURES,POLICIES,fit
from .rebound_trials import FIELDS,observed
from .tag_stream import demo as stamped

def settings(path=first.MODEL):
    value, = json.loads(path.read_text())['transfer']['conditional']
    if not 0.<=value<=100.:
        raise ValueError('invalid cutoff')
    return value


class First:
    """One first result per short target history. Never repeat a previous decision."""
    def __init__(self):
        self.cut = settings()
        self.net = first.band.validate(json.loads(first.band.MODEL.read_text()))['weights']['net']
        self.baseline = first.band.base.validate(json.loads(first.band.base.MODEL.read_text()))
        self.history = deque(maxlen=HISTORY)
        self.issued = False

    def push(self,observation):
        row = np.asarray(observation,float)
        if (row.shape!=(len(FIELDS),) or not np.isfinite(row).all()
                or row[0] not in (0.,1.) or row[1] not in (0.,1.)):
            raise ValueError('malformed optical release')
        if self.issued:
            return None
        if not row[0] or row[1]:
            self.history.clear()
        if not row[0]:
            return None
        if self.history:
            dt = row[2]-self.history[-1][2]
            if dt<=0.:
                raise ValueError('out of order linked fix')
            if not .25<=dt<=GAP:
                self.history.clear()
        self.history.append(tuple(row))
        n = len(self.history)
        if n<4:
            return None
        rows = np.array(self.history)
        x = np.zeros((n,len(POLICIES),len(FEATURES)))
        if n>=5:
            latest = fit(rows)
            if latest is not None:
                x[-1] = latest.astype('<f4')
        q = first.band.inputs(rows,x,np.array([n]))
        d = next(v[-1] for k,v,_ in first.band.base.limits(q['base'],self.baseline,0)
                 if k=='fit_pair')
        if abs(d)<=10.:
            return None
        prediction = (q['pair'][-1]+q['unit'][-1]*
                      first.band.quantiles(q['features'][-1:],self.net))
        lo,mid,hi = first.intervals(dict(prediction=prediction),'conditional',
                                     dict(conditional=[self.cut]))
        self.issued = True
        return dict(trigger_m=float(d),median_m=float(mid[0]),interval_m=[float(lo[0]),float(hi[0])],
                    direction='ahead' if lo[0]>10. else 'behind' if hi[0]< -10. else 'unresolved',
                    linked_fixes=n)


class Replay(EpochStream):
    """Use already joined comparison epochs. Do not substitute arrival as sample time."""
    def __init__(self,target):
        super().__init__(target)
        self.monitor = PathMonitor()
        self.rule = First()
        self.origin = None

    def run(self,events):
        for row in super().run(events):
            if self.origin is None:
                self.origin = row['decision_s']
            if row['decision_s']-self.origin>16.:
                raise ValueError('use one short history per replay')
            observation = observed(self.monitor,self.origin)
            result = self.rule.push(observation)
            if result is not None:
                yield dict(kind='first_candidate',comparison_s=row['t'],
                           decision_s=row['decision_s'],exposure_s=self.origin+observation[9],
                           **result)


def demo(amount):
    for event in stamped(amount):
        if event['kind']=='report':
            data = {k:v for k,v in event['data'].items()
                    if k not in ('position_sample_s','position_token')}
            event = dict(event,data=data)
        yield event


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--demo',type=float,metavar='METRES')
    src.add_argument('--events',type=Path)
    p.add_argument('--id')
    a = p.parse_args()
    if a.events and not a.id:
        p.error('choose a target with --id')
    replay = Replay('DEMO' if a.demo is not None else a.id)
    def emit(events):
        for result in replay.run(events):
            print(json.dumps(result,allow_nan=False),flush=True)
        if not replay.rule.issued:
            print(json.dumps(dict(kind='no_candidate')))
    if a.demo is not None:
        emit(demo(a.demo))
    elif str(a.events)=='-':
        emit(lines(sys.stdin))
    else:
        with a.events.open(encoding='utf-8-sig') as f:
            emit(lines(f))
