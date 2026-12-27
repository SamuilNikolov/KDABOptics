"""Local causal replay with a rolling five-report camera window."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

import numpy as np

from . import image_cache_stream as cached
from . import image_context as model
from . import image_epoch_check as check
from . import image_epoch_stream as stream
from . import image_geometry_trials as repeat
from . import image_triple_stream as triple


class Reader(triple.Reader):
    def __init__(self,spec,method='five',policy='several'):
        if method not in model.METHODS or policy not in model.POLICIES:
            raise ValueError('unknown context rule')
        self.spec = model.validate(spec)
        self.method = method
        self.policy = policy
        self.cut = 0.
        self.reset()

    def reset(self):
        super().reset()
        self.recent = deque(maxlen=5)

    def score(self,arrays):
        self.recent.append(tuple(col[-1] for col in arrays))
        saved = [np.stack(col) for col in zip(*self.recent,strict=True)]
        a,b = model.base.epoch.compare(*saved,np.zeros(len(self.recent),int),
                                       .05,floor=model.base.FLOOR)
        ready,x = model.window(*model.base.features(saved[0],a,b))
        scores = model.evidence(x[ready],self.spec['weights'])
        return a,model.base.select(ready,*scores[self.method],self.spec['cuts'][self.method][self.policy])


def verify(ds,spec,method,policy):
    return check.verify(ds,'api',method,0.,model.batches(ds,spec,policy),
                        lambda:Reader(spec,method,policy))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--demo',type=float)
    mode.add_argument('--check',type=Path)
    p.add_argument('--method',choices=model.METHODS,default='five')
    p.add_argument('--policy',choices=model.POLICIES,default='several')
    p.add_argument('--lag',type=float,default=.3)
    p.add_argument('--offset',type=float,default=500.)
    p.add_argument('--depth',type=int,choices=range(4),default=0)
    p.add_argument('--count',type=int,default=4)
    p.add_argument('--cache',choices=model.cache.CASES,default='original')
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    spec = model.validate(json.loads(a.model.read_text()))
    if a.check:
        ds = repeat.data(a.check,count=a.count,name=repeat.CONTEXT)
        value = verify(model.cache.variant(ds,a.cache,'context'),spec,a.method,a.policy)
    else:
        reader = Reader(spec,a.method,a.policy)
        events = map(json.loads,sys.stdin) if a.demo is None else cached.demo(
            a.demo,a.lag,a.offset,a.depth)
        value = dict(first=stream.replay(reader,events))
    print(json.dumps(value,allow_nan=False))
