"""Incremental signed displacement limits at each released, linked payload."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

import numpy as np

from .anchor_floor import MODEL,LEVELS,METHODS,components,lower,pack,validate
from .arrival import lines
from .epoch_demo import CLIPS
from .epoch_shift import HISTORY
from .rebound import FEATURES,POLICIES,fit
from .rebound_trials import FIELDS,observed
from .return_stream import demo
from .track_review import Review
from .velocity_tapes import Capture


class Current:
    """One sequential estimator per target. Missing support clears prior evidence."""
    def __init__(self,spec=None):
        self.spec = validate(json.loads(MODEL.read_text()) if spec is None else spec)
        self.history = deque(maxlen=HISTORY)

    def push(self,row):
        row = np.asarray(row,float)
        if (row.shape!=(len(FIELDS),) or not np.isfinite(row).all()
                or row[0] not in (0.,1.) or row[1] not in (0.,1.)):
            raise ValueError('invalid linked fix')
        if not row[0] or row[1]:
            self.history.clear()
        if not row[0]:
            return None
        if self.history and row[2]<=self.history[-1][2]:
            raise ValueError('expected increasing epochs within the link')
        self.history.append(tuple(row))
        n = len(self.history)
        linked = np.array(self.history)
        fit_now = fit(linked) if n>=5 else None
        # Only the preceding observation enters the two-ray features. The
        # history fit uses the full contiguous suffix. Match storage precision.
        pair = linked[-2:]
        x = np.zeros((len(pair),len(POLICIES),len(FEATURES)))
        if fit_now is not None:
            x[-1] = fit_now.astype('<f4')
        q = pack(pair,x,np.array([len(pair)]))
        bank = components(q,self.spec['weights'])
        active = {name:bool(part[-1][-1]) for name,part in bank.items()}
        if not any(active.values()):
            return None
        limits = {name:tuple(float(lower(part,cut)[-1]) or 0.
                             for cut in self.spec['cuts'][name])
                  for name,part in bank.items()}
        return dict(limits=limits,active=active,projection=float(row[13]),linked_fixes=n,
                    history_fit=fit_now is not None)


class Measured(Capture):
    def __init__(self,method,threshold):
        super().__init__()
        if method not in METHODS or threshold not in (0.,10.,25.):
            raise ValueError('unknown screen or threshold')
        self.method,self.threshold = method,threshold
        self.current = Current()
        self.origin = None
        self.out = deque()
        self.evaluated = self.claims = 0

    def push(self,fix,camera,now):
        row = super().push(fix,camera,now)
        if self.origin is None:
            self.origin = now
        observation = observed(self,self.origin)
        result = self.current.push(observation)
        sample = dict(kind='payload_limit',decision_s=float(now),comparison_s=float(fix.t),
                      method=self.method,threshold_m=self.threshold)
        if result is None or not result['active'][self.method]:
            sample.update(state='insufficient_geometry',signed_lower_m=None)
        else:
            self.evaluated += 1
            limit = result['limits'][self.method][LEVELS.index(.02)]
            claimed = abs(limit)>self.threshold
            self.claims += int(claimed)
            sample.update(state=('ahead' if limit>0. else 'behind') if claimed else 'unresolved',
                          signed_lower_m=limit,exposure_s=float(self.origin+observation[9]),
                          projection=result['projection'],linked_fixes=result['linked_fixes'],
                          history_fit=result['history_fit'])
        self.out.append(sample)
        return row


class CurrentReview(Review):
    def __init__(self,target,method='joint',threshold=10.):
        super().__init__(target,'keyed')
        self.agent = self.reader.monitor = Measured(method,threshold)

    def push(self,event):
        yield from super().push(event)
        while self.agent.out:
            yield dict(self.agent.out.popleft(),emitted_s=self.now)

    def status(self):
        return dict(super().status(),payload_method=self.agent.method,
                    payload_evaluated=self.agent.evaluated,payload_claims=self.agent.claims)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--demo',choices=CLIPS)
    src.add_argument('--events',type=Path)
    p.add_argument('--id')
    p.add_argument('--along-m',type=float)
    p.add_argument('--method',choices=METHODS,default='joint')
    p.add_argument('--threshold',type=float,choices=(0.,10.,25.),default=10.)
    a = p.parse_args()
    if a.events and (not a.id or a.along_m is not None):
        p.error('local replay requires --id and does not accept --along-m')
    review = CurrentReview('DEMO' if a.demo else a.id,a.method,a.threshold)
    def emit(events):
        for item in review.run(events):
            print(json.dumps(item,allow_nan=False),flush=True)
    if a.demo:
        emit(demo(a.demo,0. if a.along_m is None else a.along_m))
    elif str(a.events)=='-':
        emit(lines(sys.stdin))
    else:
        with a.events.open(encoding='utf-8-sig') as f:
            emit(lines(f))


if __name__=='__main__':
    main()
