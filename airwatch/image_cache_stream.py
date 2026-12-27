"""Offline three-report replay with cache-trained networks and duplicate monitors."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from . import image_cache as model
from . import image_epoch_check as check
from . import image_epoch_stream as stream
from . import image_geometry_trials as repeat
from . import image_triple_stream as triple


class Reader(triple.Reader):
    def __init__(self,spec,method='broad',policy='several'):
        if method not in model.METHODS or policy not in model.POLICIES:
            raise ValueError('unknown cache rule')
        self.spec = model.validate(spec)
        self.method = method
        self.policy = policy
        self.cut = 0.
        self.reset()

    def reset(self):
        super().reset()
        self.last_repeat = -np.inf

    def decision(self,row,ok,x):
        if len(row)>=2 and np.array_equal(row[-1,2:5],row[-2,2:5]):
            self.last_repeat = row[-1,0]
        # Only the final row of a three-report window can be eligible.
        scores = model.evidence(x[ok],row[ok,0]-self.last_repeat,self.spec['weights'])
        return model.base.select(ok,*scores[self.method],self.spec['cuts'][self.method][self.policy])


def demo(amount,lag,offset,depth):
    """Hold an old pair of fields for 6.5 seconds while the API epochs keep advancing."""
    if depth not in (0,1,2,3):
        raise ValueError('expected a delay of zero to three releases')
    rows = []
    position = 0
    for e in triple.demo(amount,lag,offset):
        if 'release' in e:
            rows.append((e['point'],e['velocity']))
            delay = depth if 5.<=e['release']<11.5 else 0
            position = max(position,len(rows)-1-delay)
            e['point'],e['velocity'] = rows[position]
        yield e


def verify(ds,spec,method,policy):
    return check.verify(ds,'api',method,0.,model.batches(ds,spec,policy),
                        lambda:Reader(spec,method,policy))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--demo',type=float)
    mode.add_argument('--check',type=Path)
    p.add_argument('--method',choices=model.METHODS,default='broad')
    p.add_argument('--policy',choices=model.POLICIES,default='several')
    p.add_argument('--lag',type=float,default=.3)
    p.add_argument('--offset',type=float,default=500.)
    p.add_argument('--depth',type=int,choices=range(4),default=1)
    p.add_argument('--count',type=int,default=4)
    p.add_argument('--cache',choices=model.CASES,default='pair')
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    spec = model.validate(json.loads(a.model.read_text()))
    if a.check:
        ds = repeat.data(a.check,count=a.count,name=repeat.CACHE)
        value = verify(model.variant(ds,a.cache,'test'),spec,a.method,a.policy)
    else:
        r = Reader(spec,a.method,a.policy)
        events = map(json.loads,sys.stdin) if a.demo is None else demo(a.demo,a.lag,a.offset,a.depth)
        value = dict(first=stream.replay(r,events))
    print(json.dumps(value,allow_nan=False))
