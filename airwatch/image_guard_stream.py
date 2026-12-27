"""Offline guard for a plausible timestamp error at the first candidate only."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

from . import image_epoch_check as check
from . import image_epoch_stream as stream
from . import image_geometry_trials as repeat
from . import image_guard as model
from . import image_band_stream as base
from . import image_sparse_stream as sparse


class Reader(base.Reader):
    def __init__(self,models,band,policy=model.DEFAULT):
        if policy not in model.POLICIES:
            raise ValueError('unknown clock guard')
        self.policy = policy
        super().__init__(models,band)

    def observe(self,a,b,point):
        evidence = model.evidence(a,b,point)[-1:]
        self.margin = float(model.margins(evidence,self.radius)[self.policy][0])

    def report(self,*args,**kwargs):
        result = super().report(*args,**kwargs)
        if result is not None:
            result.update(policy=self.policy,margin_m=self.margin,
                          status='discrepancy' if self.margin>0. else 'indeterminate')
        return result


def verify(ds,models,band,source,policy):
    data,tags = model.sample(ds,source)
    calls = model.band.first(data,tags,models,additional=model.evidence)
    expected = []
    for arm in calls:
        expected.extend(model.clearance(arm,band)[policy])
    return check_margins(data,tags,calls,expected,Reader,(models,band,policy),
                         'margin_m','max_margin_error_m')


def check_margins(data,tags,calls,expected,reader,args,field,output):
    sequence = iter(expected)
    errors = []
    retained = []
    class CheckedReader(reader):
        def __init__(self):
            self.expected_margin = next(sequence)
            super().__init__(*args)

        def report(self,*args):
            result = super().report(*args)
            if result is not None:
                errors.append(abs(result[field]-self.expected_margin))
                accepted = result['status']=='discrepancy'
                if accepted!=(self.expected_margin>0.) or not errors[-1]<=1.e-6:
                    raise AssertionError('clock guard mismatch')
                retained.append(accepted)
            return result
    stats = check.verify_decisions(data,tags,calls,CheckedReader)
    stats[output] = float(max(errors,default=0.))
    stats['accepted'] = sum(retained)
    return stats


def demo(amount,step):
    if not np.isfinite(step):
        raise ValueError('invalid time step')
    for e in sparse.demo(amount):
        if e.get('api',0.)>=6. and e.get('sample') is not None:
            e['sample'] += step
        yield e


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--demo',type=float)
    mode.add_argument('--check',type=Path)
    p.add_argument('--clock-step',type=float,default=0.)
    p.add_argument('--policy',choices=model.POLICIES,default=model.DEFAULT)
    p.add_argument('--source',choices=model.CHANNELS,default='reset')
    p.add_argument('--count',type=int,default=4)
    a = p.parse_args()
    models,band = model.load_models()
    if a.check:
        ds = repeat.data(a.check,count=a.count,name=repeat.GUARD)
        result = verify(ds,models,band,a.source,a.policy)
    else:
        events = map(json.loads,sys.stdin) if a.demo is None else demo(a.demo,a.clock_step)
        result = dict(first=stream.replay(Reader(models,band,a.policy),events))
    print(json.dumps(result,allow_nan=False))
