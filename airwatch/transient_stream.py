"""One local 1 Hz camera-backed candidate with empirical first-alert uncertainty."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

import numpy as np

from . import api_stream as source
from . import transient_guard as model
from . import transient_interval as band
from .arrival import lines


class First:
    def __init__(self,screen=None,interval=None,method='direction'):
        if method not in band.METHODS:
            raise ValueError('unknown interval method')
        self.screen = model.validate(json.loads(model.MODEL.read_text()) if screen is None else screen)
        self.interval = band.validate(json.loads(band.MODEL.read_text()) if interval is None else interval)
        self.method = method
        self.history = deque(maxlen=1+max(model.api.transport.LAGS))
        self.issued = False

    def push(self,observation):
        row = np.asarray(observation,float)
        if (row.shape!=(len(source.FIELDS),) or not np.isfinite(row).all()
                or row[0] not in (0.,1.) or row[1] not in (0.,1.)):
            raise ValueError('invalid observation')
        if self.issued:
            return None
        if not row[0] or row[1]:
            self.history.clear()
        if not row[0]:
            return None
        if self.history and row[2]<=self.history[-1][2]:
            raise ValueError('non-increasing comparison time')
        self.history.append(tuple(row))
        n = len(self.history)
        if n<2:
            return None
        # Evaluate only the latest row. The historical rows in this rolling
        # buffer may no longer have the context they had when released.
        f = model.api.transport.features(np.asarray(self.history),np.array([n]))
        if not f['valid'][-1]:
            return None
        q = {k:v[-1:] for k,v in f.items()}
        net = self.screen['net']
        z,point = model.score(q,net)
        a,b = self.screen['cuts']['worst']['joint']
        if -b<=z[0]<=a:
            return None
        unit = np.hypot(q['unit'],.9*q['speed'])
        est = q['level'][:,None]+unit[:,None]*model.api.band.quantiles(q['x'],net)
        lo,hi = band.bounds(est,self.method,self.interval)
        self.issued = True
        return dict(estimate_m=float(point[0]),interval_m=[float(lo[0]),float(hi[0])],
                    direction='ahead' if lo[0]>10. else 'behind' if hi[0]< -10. else 'unresolved',
                    calibration=self.method,linked_fixes=n)


class Replay(source.Replay):
    def __init__(self,target,method='direction'):
        super().__init__(target)
        self.rule = First(method=method)


def demo(amount):
    """A three-report increase in hidden age on the straight 55 m/s example."""
    from sitegeo import enu,llh
    for event in source.demo(amount):
        if event['kind']=='report' and event['data']['position_t']>=10.:
            row = event['data']
            p = enu(row['lon'],row['lat'],row['h'])
            row['lon'],row['lat'],row['h'] = llh(p+np.array([44.,0.,0.])).tolist()
        yield event


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--demo',type=float)
    src.add_argument('--events',type=Path)
    p.add_argument('--id')
    p.add_argument('--interval',choices=band.METHODS,default='direction')
    a = p.parse_args()
    if a.events and not a.id:
        p.error('supply --id for recordings')
    replay = Replay(a.id if a.events else 'DEMO',a.interval)
    def emit(events):
        for row in replay.run(events):
            print(json.dumps(row,allow_nan=False),flush=True)
        if not replay.rule.issued:
            print(json.dumps(dict(kind='no_candidate',pending=len(replay.pending))))
    if a.demo is not None:
        emit(demo(a.demo))
    elif str(a.events)=='-':
        emit(lines(sys.stdin))
    else:
        with a.events.open(encoding='utf-8-sig') as f:
            emit(lines(f))
