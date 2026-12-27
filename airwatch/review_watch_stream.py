"""One cumulative call per episode with explicit evidence and processing clocks."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from . import bridge_review_stream as source
from . import review_watch as model
from .arrival import lines


class Watch:
    def __init__(self,method='fused',budget='one_per_thousand',rule='distinct',
                 calibration='nominal',*,watch_spec=None,**kwargs):
        if method not in model.METHODS or budget not in model.BUDGETS or rule not in model.RULES:
            raise ValueError('invalid review policy')
        if watch_spec is None:
            watch_spec = model.validate(json.loads(model.MODEL.read_text()))
        self.review = source.Review(method,budget,**kwargs)
        self.limit = model.threshold(watch_spec,method,budget,rule,calibration)
        self.rule,self.calibration = rule,calibration
        self.issued = False
        self.epochs,self.counts,self.ratios = [],[],[]

    def consume(self,records):
        for item in records:
            if self.issued:
                return
            if item['direction']=='ahead':
                self.issued = True
                yield item
                return
            initial = item['kind']=='first_candidate'
            row = 0 if initial else item['added_fixes']
            g = item['guard'] if initial else item
            prior = self.review.candidate
            self.epochs.append(self.review.history[row][9])
            self.counts.append(row)
            self.ratios.append(g['score']/g['cutoff'] if prior['prior_direction']=='behind' else 0.)
            fresh = model.freshness(np.array([self.counts]),np.array([self.epochs]))
            z = model.levels(np.array([self.ratios]),fresh)[self.rule][0,-1]
            if z>self.limit:
                self.issued = True
                yield dict(kind='first_resolution',comparison_s=item['comparison_s'],
                           candidate_s=self.review.start,decision_s=item['decision_s'],
                           horizon_s=model.STAGES[len(self.ratios)-1],
                           cutoff_s=item.get('cutoff_s',self.review.start),
                           direction='behind',estimate_m=prior['candidate_m'],
                           method=self.review.method,rule=self.rule,calibration=self.calibration,
                           budget=self.review.first.budget,added_fixes=row,
                           fresh_looks=int(fresh.sum()),statistic=float(z),threshold=self.limit)
                return

    def push(self,row,now,comparison):
        if self.issued:
            return []
        return list(self.consume(self.review.push(row,now,comparison)))

    def advance(self,now):
        if self.issued:
            return []
        return list(self.consume(self.review.advance(now)))


class Replay(source.APIReplay):
    def __init__(self,target,**kwargs):
        super().__init__(target)
        self.rule = source.LinkedRows()
        self.watch = Watch(**kwargs)

    def run(self,events):
        last = -np.inf
        def timed():
            nonlocal last
            for event in events:
                last = float(event['arrival_s'])
                yield event
        for item in super().run(timed()):
            yield from self.watch.push(item['observation'],item['decision_s'],item['comparison_s'])
            if self.watch.issued:
                return
        if last>self.watch.review.now:
            yield from self.watch.advance(last)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--demo',type=float)
    src.add_argument('--events',type=Path)
    p.add_argument('--delay',type=float)
    p.add_argument('--id')
    p.add_argument('--method',choices=model.METHODS,default='fused')
    p.add_argument('--budget',choices=model.BUDGETS,default=model.BUDGETS[0])
    p.add_argument('--rule',choices=model.RULES,default='distinct')
    p.add_argument('--calibration',choices=model.CALIBRATIONS,default='nominal')
    a = p.parse_args()
    if a.events and (not a.id or a.delay is not None):
        p.error('use --id and omit --delay for recordings')
    replay = Replay(a.id if a.events else 'DEMO',method=a.method,budget=a.budget,
                    rule=a.rule,calibration=a.calibration)
    def emit(events):
        for result in replay.run(events):
            print(json.dumps(result,allow_nan=False))
        if not replay.watch.issued:
            print(json.dumps(dict(kind='no_resolution',looks=len(replay.watch.ratios),
                                  pending_horizons_s=replay.watch.review.pending)))
    if a.demo is not None:
        emit(source.original.demo(a.demo,.8 if a.delay is None else a.delay))
    elif str(a.events)=='-':
        emit(lines(sys.stdin))
    else:
        with a.events.open(encoding='utf-8-sig') as f:
            emit(lines(f))
