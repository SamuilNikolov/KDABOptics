"""Offline three-fix replay. Camera matching uses only the API comparison time."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from . import image_epoch_check as check
from . import image_epoch_stream as stream
from . import image_geometry_stream as geometry
from . import image_geometry_trials as repeat
from . import image_triple as model
from . import image_triple_results as results


class Reader(stream.Reader):
    """No measurement timestamps. Prior image matches are immutable."""

    def __init__(self,spec,method='history',policy='strict'):
        if method not in model.METHODS or policy not in model.POLICIES:
            raise ValueError('unknown triple rule')
        self.spec = model.validate(spec)
        self.method = method
        self.policy = policy
        self.cut = 0.
        self.reset()

    def reset(self):
        super().reset()
        self.penultimate = None

    def report(self,release,api,sample=None,point=None,velocity=None):
        # Ignore the sample field even if the upstream replay supplies it.
        return super().report(release,api,api,point,velocity)

    def score(self,arrays):
        if self.penultimate is not None:
            arrays = [np.concatenate((np.expand_dims(x,0),y))
                      for x,y in zip(self.penultimate,arrays,strict=True)]
        a,b = model.epoch.compare(*arrays,np.zeros(len(arrays[0]),int),.05,floor=model.FLOOR)
        ok,x = model.features(arrays[0],a,b)
        selected = self.decision(arrays[0],ok,x)
        self.penultimate = self.previous
        return a,selected

    def decision(self,row,ok,x):
        scores = model.evidence(x[ok],self.spec['weights'])
        return model.select(ok,*scores[self.method],self.spec['cuts'][self.method][self.policy])


def demo(amount,lag,offset):
    for event in geometry.demo(amount,lag,offset=offset):
        event.pop('sample',None)
        yield event


def verify(ds,spec,method,policy):
    return check.verify(ds,'api',method,0.,model.batches(ds,spec,policy),
                        lambda:Reader(spec,method,policy))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--demo',type=float)
    mode.add_argument('--check',type=Path)
    p.add_argument('--method',choices=model.METHODS,default='history')
    p.add_argument('--policy',choices=model.POLICIES,default='strict')
    p.add_argument('--lag',type=float,default=.3)
    p.add_argument('--offset',type=float,default=500.)
    p.add_argument('--count',type=int,default=4)
    p.add_argument('--cache',choices=results.CHALLENGES,default='original')
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    spec = model.validate(json.loads(a.model.read_text()))
    if a.check:
        ds = results.challenge(repeat.data(a.check,count=a.count),a.cache)
        value = verify(ds,spec,a.method,a.policy)
    else:
        r = Reader(spec,a.method,a.policy)
        events = map(json.loads,sys.stdin) if a.demo is None else demo(a.demo,a.lag,a.offset)
        value = dict(first=stream.replay(r,events))
    print(json.dumps(value,allow_nan=False))
