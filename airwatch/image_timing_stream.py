"""Local ordered replay using only reported ages, motion and delivered camera evidence."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from . import image_guard_stream as previous
from . import image_timing as model


class Reader(previous.base.Reader):
    def __init__(self,models,band,spec,method='network',budget='strict'):
        if method not in model.METHODS or budget not in model.defense.BUDGETS:
            raise ValueError('unknown timing screen')
        self.method_name = method
        self.budget = budget
        self.gate = spec['weights']
        self.threshold = spec['cuts'][method][budget]
        super().__init__(models,band)

    def observe(self,a,b,point):
        row = np.stack((self.previous[0][:2],self.incoming[:2]))
        tags = np.array([self.previous[1],self.incoming[2]])
        e = model.evidence(a,b,point,row,tags)[-1:]
        x = model.band.features(a,b,point)[-1:]
        self.margin = float(model.scores(x,e,self.gate)[self.method_name][0]-self.threshold)

    def report(self,release,api,sample,point,velocity):
        self.incoming = release,api,sample
        result = super().report(release,api,sample,point,velocity)
        if result is not None:
            result.update(screen=self.method_name,budget=self.budget,score_margin=self.margin,
                          status='discrepancy' if self.margin>0. else 'indeterminate')
        return result


def verify(ds,models,band,spec,source,method,budget):
    tags = model.sample(ds,source,model.SALT)
    calls = model.candidates(ds,tags,models)
    expected = []
    for arm in calls:
        score = model.scores(arm['x'],arm['evidence'],spec['weights'])[method]
        expected.extend(score-spec['cuts'][method][budget])
    return previous.check_margins(ds,tags,calls,expected,Reader,
                                  (models,band,spec,method,budget),
                                  'score_margin','max_score_difference')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--demo',type=float)
    mode.add_argument('--check',type=Path)
    p.add_argument('--method',choices=model.METHODS,default='network')
    p.add_argument('--budget',choices=model.defense.BUDGETS,default='strict')
    p.add_argument('--source',choices=model.CHANNELS,default='mix05')
    p.add_argument('--clock-step',type=float,default=0.)
    p.add_argument('--count',type=int,default=4)
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    models,band = model.defense.guard.load_models()
    spec = model.validate(json.loads(a.model.read_text()))
    if a.check:
        ds = model.defense.repeat.data(a.check,count=a.count,name=model.defense.repeat.TIMING)
        result = verify(ds,models,band,spec,a.source,a.method,a.budget)
    else:
        events = map(json.loads,sys.stdin) if a.demo is None else previous.demo(a.demo,a.clock_step)
        reader = Reader(models,band,spec,a.method,a.budget)
        result = dict(first=previous.stream.replay(reader,events))
    print(json.dumps(result,allow_nan=False))
