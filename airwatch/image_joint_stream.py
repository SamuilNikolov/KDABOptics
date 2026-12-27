"""Local ordered replay of a joint-budget camera check on a single track."""
import argparse
import json
from pathlib import Path
import sys

from . import image_confirm_stream as replay
from . import image_joint as joint
from . import image_joint_results as report


class Reader(replay.Reader):
    def __init__(self,models,early,late,spec,group='expanded',budget='strict',method='joint'):
        if group not in joint.SUITES or method not in joint.METHODS:
            raise ValueError('unknown calibration or second stage')
        super().__init__(models,early,late,'direct' if method=='immediate' else 'rescue',budget)
        self.rule = method
        self.boundary = spec['cuts'][group][budget][method]['cut']

    def choose(self):
        x = joint.scores(self.frozen,self.early,self.late)
        pair = joint.margins(x,self.early,self.late,self.budget,self.rule)
        return joint.select(pair,self.boundary)


def verify(ds,models,early,late,spec,source,group,budget,method):
    tags = joint.model.timing.sample(ds,source,joint.SALT)
    calls = joint.model.collect(ds,tags,models)
    logits = [joint.scores(a,early,late) for a in calls]
    _,arms = report.outcome(calls,logits,early,late,spec,group,budget,method)
    def create():
        return Reader(models,early,late,spec,group,budget,method)
    return replay.check_calls(ds,tags,calls,arms,create)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--demo',type=float)
    mode.add_argument('--check',type=Path)
    p.add_argument('--method',choices=joint.METHODS,default='joint')
    p.add_argument('--group',choices=joint.SUITES,default='expanded')
    p.add_argument('--budget',choices=joint.BUDGETS,default='strict')
    p.add_argument('--source',choices=report.report.CHANNELS,default='mix05')
    p.add_argument('--clock-step',type=float,default=0.)
    p.add_argument('--count',type=int,default=4)
    p.add_argument('--model',type=Path,default=joint.MODEL)
    a = p.parse_args()
    models = joint.model.band.load_models()
    early,late = joint.networks()
    spec = joint.validate(json.loads(a.model.read_text()))
    if a.check:
        ds = report.repeat.data(a.check,count=a.count,name=report.repeat.JOINT)
        result = verify(ds,models,early,late,spec,a.source,a.group,a.budget,a.method)
    else:
        events = map(json.loads,sys.stdin) if a.demo is None else replay.demo.demo(a.demo,a.clock_step)
        reader = Reader(models,early,late,spec,a.group,a.budget,a.method)
        for event in events:
            if 'arrival' in event:
                reader.frame(**event)
            else:
                reader.report(**event)
        result = dict(first=reader.finish())
    print(json.dumps(result,allow_nan=False))
