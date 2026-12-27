"""Compare conservative hidden-age screens on one local keyed episode."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

import numpy as np

from .arrival import lines
from .epoch_demo import CLIPS,load
from .epoch_shift import HISTORY
from .position_stream import tape
from .rebound import fit
from .rebound_trials import FIELDS,observed
from . import return_pair
from .return_model import MODEL,validate
from .track_review import Review
from .velocity_tapes import Capture


class Screens:
    """First pass per method. A missing ray or discontinuity clears the history."""
    def __init__(self):
        self.spec = validate(json.loads(MODEL.read_text()))
        self.base = return_pair.previous()
        self.pair = json.loads(return_pair.MODEL.read_text())
        self.cuts = dict(camera=self.base['cuts']['camera']['wide'],
                         margin=self.spec['cuts']['margin'],contrast=self.spec['cuts']['contrast'],
                         **self.pair['cuts'])
        if not np.isfinite(list(self.cuts.values())).all():
            raise ValueError('invalid score limits')
        self.history = deque(maxlen=HISTORY)
        self.sent = set()
        self.evaluated = 0

    def push(self,row,now):
        if len(row)!=len(FIELDS) or not np.isfinite(row).all() or not np.isfinite(now):
            raise ValueError('invalid release')
        if not row[0] or row[1]:
            self.history.clear()
        if not row[0]:
            return []
        self.history.append(tuple(row))
        if len(self.history)<5:
            return []
        result = fit(np.array(self.history))
        if result is None:
            return []
        self.evaluated += 1
        x = result[None].astype('<f4').astype(float)
        bank = return_pair.branches(x,self.spec['weights'],self.base)
        values = dict(camera=bank['camera'],margin=bank['union'],contrast=bank['learned'],
                      **return_pair.combine(bank,self.pair['scales']))
        out = []
        for k,(score,d) in values.items():
            if k not in self.sent and score[0]>self.cuts[k]:
                self.sent.add(k)
                out.append(dict(kind='timing_screen',method=k,decision_s=float(now),
                                along_m=float(d[0]),score=float(score[0]),cut=self.cuts[k]))
        passed = bool(return_pair.guarded(bank,self.cuts)[0])
        route = 'camera' if passed else 'margin'
        score,d = values[route]
        for key,ok in (('guard',passed),('rescue',score[0]>self.cuts[route])):
            if key not in self.sent and ok:
                self.sent.add(key)
                out.append(dict(kind='timing_screen',method=key,decision_s=float(now),
                                route=route,along_m=float(d[0]),score=float(score[0]),
                                cut=self.cuts[route]))
        return out


class Compared(Capture):
    def __init__(self):
        super().__init__()
        self.screens = Screens()
        self.out = deque()
        self.origin = None

    def push(self,fix,camera,now):
        row = super().push(fix,camera,now)
        if self.origin is None:
            self.origin = now
        self.out.extend(self.screens.push(observed(self,self.origin),now))
        return row


class Comparison(Review):
    def __init__(self,target):
        super().__init__(target,'keyed')
        self.agent = self.reader.monitor = Compared()

    def push(self,event):
        yield from super().push(event)
        while self.agent.out:
            yield dict(self.agent.out.popleft(),emitted_s=self.now)

    def status(self):
        screens = self.agent.screens
        return dict(super().status(),screen_prefixes=screens.evaluated,
                    screen_responses=sorted(screens.sent))


def demo(label,amount):
    """Controlled offset in a bundled local trace only. No network transport."""
    from sitegeo import enu,llh
    if not np.isfinite(amount) or abs(amount)>65.:
        raise ValueError('use a simulated offset within 65 m')
    start = load(label)['start_s']
    for event in tape(label,'hidden'):
        if event['kind']=='report' and event['data']['t']>=start and amount:
            row = event['data']
            v = np.array(row['velocity_enu_mps'])
            point = enu(row['lon'],row['lat'],row['h'])
            lon,lat,h = llh(point+amount*v/np.linalg.norm(v)).tolist()
            event = dict(event,data=dict(row,lon=lon,lat=lat,h=h))
        yield event


def main():
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--demo',choices=CLIPS)
    src.add_argument('--events',type=Path)
    p.add_argument('--id')
    p.add_argument('--along-m',type=float)
    a = p.parse_args()
    if a.events and (not a.id or a.along_m is not None):
        p.error('local replay requires --id and does not accept --along-m')
    monitor = Comparison('DEMO' if a.demo else a.id)
    def emit(events):
        for event in monitor.run(events):
            print(json.dumps(event,allow_nan=False),flush=True)
    if a.demo:
        emit(demo(a.demo,0. if a.along_m is None else a.along_m))
    elif str(a.events)=='-':
        emit(lines(sys.stdin))
    else:
        with a.events.open(encoding='utf-8-sig') as f:
            emit(lines(f))


if __name__=='__main__':
    main()
