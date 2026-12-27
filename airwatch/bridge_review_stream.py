"""Reassess the same report at elapsed deadlines. Never backdate a revision."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

import numpy as np

from . import bridge_delay_stream as original
from . import bridge_review as model
from .arrival import lines
from .api_stream import Replay as APIReplay


class First(original.First):
    def resolve(self,f):
        self.features = f
        return super().resolve(f)


class Review:
    def __init__(self,method='fused',budget=original.BUDGET,*,spec=None,spec_range=None,**kwargs):
        if method not in model.ABLATIONS:
            raise ValueError('unknown method')
        self.first = First('motion',budget,spec=spec_range,**kwargs)
        self.spec = model.validate(json.loads(model.MODEL.read_text())) if spec is None else spec
        self.method = method
        self.now = -np.inf
        self.pending = []
        self.history = []
        self.releases = []

    def revise(self,horizon):
        n = len(self.history)
        view = model.follow.revisit(np.asarray(self.history),np.asarray(self.releases),
                                    np.array([n]),np.array([0]),np.array([0]),horizon)
        count = int(view['count'][0])
        f = self.first.features
        w = self.spec['fits'][str(horizon)][self.method]
        score,net,huber = model.predict(f,view,self.method,w,self.prior)
        threshold = (w['cuts'][self.first.budget] if count else self.candidate['guard']['cutoff'])
        accepted = self.candidate['prior_direction']=='behind' and score[0]>threshold
        return dict(kind='retrospective',comparison_s=self.comparison,
                    initial_decision_s=self.start,cutoff_s=self.start+horizon,decision_s=self.now,
                    horizon_s=horizon,added_fixes=count,method=self.method,
                    direction='behind' if accepted else 'unresolved',
                    estimate_m=self.candidate['candidate_m'] if accepted else None,
                    score=float(score[0]),cutoff=threshold,
                    network_candidate_m=float(net[0]),huber_candidate_m=float(huber[0]))

    def advance(self,now):
        """Advance a local clock. Close a deadline only after all equal-time deliveries."""
        if not np.isfinite(now) or now<self.now:
            raise ValueError('release clock must be monotone')
        self.now = now
        output = []
        while self.pending and now-self.start>self.pending[0]+1.e-9:
            output.append(self.revise(self.pending.pop(0)))
        return output

    def push(self,row,now,comparison):
        row = np.asarray(row,float)
        if (row.shape!=(len(model.delay.study.FIELDS),) or not np.isfinite(row).all()
                or not np.isfinite(comparison) or row[0] not in (0.,1.) or row[1] not in (0.,1.)):
            raise ValueError('invalid observation')
        out = self.advance(now)
        if self.first.issued:
            if self.pending and len(self.history)<=model.follow.LIMIT:
                self.history.append(row.copy())
                self.releases.append(now)
            return out
        r = self.first.push(row)
        if r is None:
            return out
        out.append(dict(deepcopy(r),kind='first_candidate',comparison_s=comparison,decision_s=now))
        if r['direction']!='ahead':
            self.start,self.comparison,self.candidate = now,comparison,r
            self.history.append(row.copy())
            self.releases.append(now)
            self.pending = list(model.follow.HORIZONS)
            self.prior = model.delay.predict(self.first.features,self.first.delay['fit'])
        return out


class LinkedRows:
    def push(self,row):
        return dict(observation=row)


class Replay(APIReplay):
    def __init__(self,target,**kwargs):
        super().__init__(target)
        self.rule = LinkedRows()
        self.review = Review(**kwargs)

    def run(self,events):
        # The parent manages association and release timing. Its emitted row
        # contains the real decision clock, independently of the comparison time.
        last = -np.inf
        def timed():
            nonlocal last
            for event in events:
                last = float(event['arrival_s'])
                yield event
        for item in super().run(timed()):
            yield from self.review.push(item['observation'],item['decision_s'],item['comparison_s'])
        if last>self.review.now:
            yield from self.review.advance(last)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--demo',type=float)
    src.add_argument('--events',type=Path)
    p.add_argument('--delay',type=float)
    p.add_argument('--id')
    p.add_argument('--method',choices=model.ABLATIONS,default='fused')
    p.add_argument('--budget',choices=('one_per_thousand','five_per_thousand'),
                   default=original.BUDGET)
    a = p.parse_args()
    if a.events and (not a.id or a.delay is not None):
        p.error('use --id and omit --delay for recordings')
    replay = Replay(a.id if a.events else 'DEMO',method=a.method,budget=a.budget)
    def emit(events):
        for result in replay.run(events):
            print(json.dumps(result,allow_nan=False))
        if not replay.review.first.issued:
            print(json.dumps(dict(kind='no_candidate',pending=len(replay.pending))))
        elif replay.review.pending:
            print(json.dumps(dict(kind='end_of_input',pending_horizons_s=replay.review.pending)))
    if a.demo is not None:
        emit(original.demo(a.demo,.8 if a.delay is None else a.delay))
    elif str(a.events)=='-':
        emit(lines(sys.stdin))
    else:
        with a.events.open(encoding='utf-8-sig') as f:
            emit(lines(f))
