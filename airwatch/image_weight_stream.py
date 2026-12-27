"""Offline replay of bounded distance estimates at the same sparse first alert."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from . import image_sparse_stream as base
from . import image_weight as model
from . import image_weight_results as report


class Reader(base.Reader):
    def __init__(self,detector,spec,method='logistic',estimate='robust'):
        if estimate not in model.ESTIMATES:
            raise ValueError('unknown distance rule')
        self.estimate = estimate
        self.fusion = model.validate(spec)['weights']
        super().__init__(detector,method)

    def score(self,arrays):
        a,b = model.sparse.epoch.compare(*arrays,np.zeros(len(arrays[0]),int),
                                         model.geometry.SIGMA,floor=model.geometry.FLOOR)
        valid,z,_ = model.geometry.screens(a,b,self.weights)[self.method]
        value = model.estimates(a,b,self.fusion)[self.estimate]
        return a,(valid,z,value)


def verify(ds,spec,detector,source,method,estimate):
    sample = model.sparse.channel(ds,source,salt=model.TEST_SALT)
    decisions = report.decisions(ds,sample,spec,detector)[method,estimate]
    return base.check.verify_decisions(ds,sample,decisions,lambda:Reader(detector,spec,method,estimate))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--demo',type=float)
    mode.add_argument('--check',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    p.add_argument('--method',choices=model.sparse.METHODS,default='logistic')
    p.add_argument('--estimate',choices=model.ESTIMATES,default='robust')
    p.add_argument('--source',choices=report.CHANNELS,default='half')
    p.add_argument('--count',type=int,default=4)
    a = p.parse_args()
    detector = model.geometry.validate(json.loads(model.geometry.MODEL.read_text()))
    spec = model.validate(json.loads(a.model.read_text()))
    if a.check:
        ds = report.repeat.data(a.check,count=a.count,name=report.repeat.WEIGHT)
        result = verify(ds,spec,detector,a.source,a.method,a.estimate)
    else:
        events = map(json.loads,sys.stdin) if a.demo is None else base.demo(a.demo)
        reader = Reader(detector,spec,a.method,a.estimate)
        result = dict(first=base.stream.replay(reader,events))
    print(json.dumps(result,allow_nan=False))
