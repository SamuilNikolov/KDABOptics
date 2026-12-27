"""Replay a control-calibrated clock ambiguity screen on ordered local events."""
import argparse
import json
import sys
from pathlib import Path

from . import image_defense as model
from . import image_guard_stream as previous


class Reader(previous.base.Reader):
    def __init__(self,models,band,spec,method='learned',panel='external',budget='strict'):
        if method not in model.METHODS or panel not in model.PANELS or budget not in model.BUDGETS:
            raise ValueError('unknown clock calibration')
        self.screen = method
        self.panel = panel
        self.budget = budget
        self.threshold = spec['cuts'][panel][method][budget]
        self.gate = spec['weights']
        super().__init__(models,band)

    def observe(self,a,b,point):
        x = model.band.features(a,b,point)[-1:]
        evidence = model.guard.evidence(a,b,point)[-1:]
        value = model.scores(x,evidence,self.gate)[self.screen][0]
        self.margin = float(value-self.threshold)

    def report(self,*args,**kwargs):
        result = super().report(*args,**kwargs)
        if result is not None:
            result.update(screen=self.screen,calibration=self.panel,budget=self.budget,
                          score_margin=self.margin,
                          status='discrepancy' if self.margin>0. else 'indeterminate')
        return result


def verify(ds,models,band,spec,source,method,panel,budget):
    data,tags = model.guard.sample(ds,source,salt=model.SALT)
    calls = model.band.first(data,tags,models,additional=model.guard.evidence)
    expected = []
    for arm in calls:
        scores = model.scores(arm['x'],arm['evidence'],spec['weights'])
        expected.extend(scores[method]-spec['cuts'][panel][method][budget])
    return previous.check_margins(data,tags,calls,expected,Reader,
                                  (models,band,spec,method,panel,budget),
                                  'score_margin','max_score_difference')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--demo',type=float)
    mode.add_argument('--check',type=Path)
    p.add_argument('--clock-step',type=float,default=0.)
    p.add_argument('--model',type=Path,default=model.MODEL)
    p.add_argument('--method',choices=model.METHODS,default='learned')
    p.add_argument('--cal',choices=model.PANELS,default='external')
    p.add_argument('--budget',choices=model.BUDGETS,default='strict')
    p.add_argument('--source',choices=model.guard.CHANNELS,default='noisy_reset')
    p.add_argument('--count',type=int,default=4)
    a = p.parse_args()
    models,band = model.guard.load_models()
    spec = model.validate(json.loads(a.model.read_text()))
    if a.check:
        ds = model.repeat.data(a.check,count=a.count,name=model.repeat.DEFENSE)
        result = verify(ds,models,band,spec,a.source,a.method,a.cal,a.budget)
    else:
        events = map(json.loads,sys.stdin) if a.demo is None else previous.demo(a.demo,a.clock_step)
        reader = Reader(models,band,spec,a.method,a.cal,a.budget)
        result = dict(first=previous.stream.replay(reader,events))
    print(json.dumps(result,allow_nan=False))
