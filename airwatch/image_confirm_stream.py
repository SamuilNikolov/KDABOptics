"""One causal follow-up check on a frozen first 1 Hz candidate."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from . import image_confirm as model
from . import image_confirm_results as report
from . import image_epoch_check as check
from . import image_guard_stream as demo
from . import image_weight_stream as base


class Reader(base.Reader):
    """Only return decisions when available. A rejected follow-up cannot be retried."""

    def __init__(self,models,early,late,policy='rescue',budget='strict'):
        if policy not in report.POLICIES or budget not in model.timing.defense.BUDGETS:
            raise ValueError('unknown confirmation policy')
        self.early = early
        self.late = late
        self.policy = policy
        self.budget = budget
        super().__init__(models[1],models[0])

    def reset(self):
        super().reset()
        self.result = None
        self.frozen = None
        self.pending = False

    def score(self,arrays):
        geometry = model.band.weight.geometry
        a,b = model.band.sparse.epoch.compare(*arrays,np.zeros(len(arrays[0]),int),
                                              geometry.SIGMA,floor=geometry.FLOOR)
        valid,z,_ = geometry.screens(a,b,self.weights)[self.method]
        point = model.band.weight.estimates(a,b,self.fusion)['robust']
        row,tags = arrays[:2]
        if self.first is None and valid[-1] and abs(z[-1])>self.cut:
            e = model.timing.evidence(a,b,point,row,tags)
            x = model.timing.features(model.band.features(a,b,point),e)
            self.frozen = dict(x=x[-1:].copy(),issued=np.ones(1,bool),
                               available=np.zeros(1,bool),extra=np.zeros((1,len(model.EXTRA))))
        elif self.pending and self.usable_time:
            ok,extra = model.later(a,b,row,tags,np.array([0]),np.array([1]),
                                   np.array([self.first['displacement_m']]))
            self.frozen.update(available=ok,extra=np.where(ok[:,None],extra,0.))
        return a,(valid,z,point)

    def decide(self,when,status):
        self.pending = False
        self.result = dict(self.first,decision_s=float(when),status=status,
                           wait_s=float(when-self.first['release_s']))
        return self.result

    def expire(self,now):
        if self.pending and now>self.first['release_s']+model.MAX_WAIT:
            return self.decide(self.first['release_s']+model.MAX_WAIT,'indeterminate')
        return None

    def frame(self,arrival,t,objects):
        super().frame(arrival,t,objects)
        return self.expire(arrival)

    def choose(self):
        return report.select(self.frozen,self.early,self.late,self.budget,self.policy)

    def report(self,release,api,sample,point,velocity):
        self.usable_time = sample is not None and sample<=release
        found = super().report(release,api,sample,point,velocity)
        timeout = self.expire(release)
        if timeout is not None:
            return timeout
        if found is not None:
            now,_ = self.choose()
            if now[0]:
                return self.decide(release,'discrepancy')
            if self.policy=='direct':
                return self.decide(release,'indeterminate')
            self.pending = True
        elif self.pending and self.usable_time:
            _,later = self.choose()
            return self.decide(release,'discrepancy' if later[0] else 'indeterminate')
        return None

    def finish(self):
        if self.pending:
            return self.decide(self.now,'indeterminate')
        return self.result


def verify(ds,models,early,late,source,policy,budget):
    tags = model.timing.sample(ds,source,model.SALT)
    calls = model.collect(ds,tags,models)
    _,arms = report.outcome(calls,early,late,budget,policy)
    return check_calls(ds,tags,calls,arms,lambda:Reader(models,early,late,policy,budget))


def check_calls(ds,tags,calls,arms,factory):
    results = []
    last = []
    def create():
        if last:
            results.append(last.pop().finish())
        reader = factory()
        last.append(reader)
        return reader
    stats = check.verify_decisions(ds,tags,calls,create)
    results.append(last.pop().finish())
    seq = iter(results)
    accepted,delayed = [],[]
    for arm in arms:
        for i,use in enumerate(arm['issued']):
            result = next(seq)
            if bool(result and result['status']=='discrepancy')!=use:
                raise AssertionError(('status',i))
            if use:
                wait = arm['wait'][i] if arm['delayed'][i] else 0.
                if abs(result['wait_s']-wait)>1.e-7:
                    raise AssertionError(('decision time',i))
        accepted.append(int(arm['issued'].sum()))
        delayed.append(int(arm['delayed'].sum()))
    return dict(stats,accepted=accepted,delayed=delayed)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--demo',type=float)
    mode.add_argument('--check',type=Path)
    p.add_argument('--policy',choices=report.POLICIES,default='rescue')
    p.add_argument('--budget',choices=model.timing.defense.BUDGETS,default='strict')
    p.add_argument('--source',choices=report.CHANNELS,default='mix05')
    p.add_argument('--clock-step',type=float,default=0.)
    p.add_argument('--count',type=int,default=2)
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    models = model.band.load_models()
    early = model.timing.validate(json.loads(model.timing.MODEL.read_text()))
    late = model.validate(json.loads(a.model.read_text()))
    if a.check:
        repeat = model.timing.defense.repeat
        ds = repeat.data(a.check,count=a.count,name=repeat.CONFIRM)
        result = verify(ds,models,early,late,a.source,a.policy,a.budget)
    else:
        events = map(json.loads,sys.stdin) if a.demo is None else demo.demo(a.demo,a.clock_step)
        reader = Reader(models,early,late,a.policy,a.budget)
        for event in events:
            if 'arrival' in event:
                reader.frame(**event)
            else:
                reader.report(**event)
        result = dict(first=reader.finish())
    print(json.dumps(result,allow_nan=False))
