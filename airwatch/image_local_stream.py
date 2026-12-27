"""Causal local-calibration replay. Matched thresholds are scenario diagnostics only."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from . import image_cache_stream as cached
from . import image_context_stream as history
from . import image_epoch_check as check
from . import image_epoch_stream as stream
from . import image_local as model


class Reader(history.Reader):
    """Fixed model and thresholds for a single track. Retain only five scored releases."""

    def __init__(self,network,spec,method='broad',policy='worst',budget='strict',case=None):
        if method not in model.METHODS or policy not in model.POLICIES or budget not in model.RATES:
            raise ValueError('unknown local calibration')
        model.validate(spec,model.context.validate(network))
        self.threshold = model.cutoff(spec,method,policy,budget,case)
        self.method = method
        self.keys = ('hard','joint') if method=='consensus' else (
            'frozen' if method=='broad' else method,)
        self.weights = {k:network['weights'][k] for k in self.keys}
        self.cut = 0.
        self.reset()

    def score(self,arrays):
        self.recent.append(tuple(col[-1] for col in arrays))
        saved = [np.stack(col) for col in zip(*self.recent,strict=True)]
        a,b = model.base.epoch.compare(*saved,np.zeros(len(self.recent),int),
                                       .05,floor=model.base.FLOOR)
        ok,x = model.base.features(saved[0],a,b)
        if self.method!='broad':
            ok,x = model.context.window(ok,x)
        # Earlier rows are past decisions. Only the new release needs inference.
        ok[:-1] = False
        if not ok[-1]:
            return a,(ok,np.zeros(len(ok)),np.zeros(len(ok)))
        z = x[-1:]
        if self.method=='short':
            z = model.context.masked(z)
        if self.method=='frozen':
            z = z[:,:model.base.WIDTH]
        score,point = model.base.infer(z,self.weights[self.keys[0]])
        if len(self.keys)>1:
            other,amount = model.base.infer(z,self.weights[self.keys[1]])
            score,point = np.minimum(score,other),.5*(point+amount)
        return a,model.base.select(ok,score,point,self.threshold)


def verify(ds,network,spec,method,policy,budget,case):
    threshold = model.cutoff(spec,method,policy,budget,case)
    def batches():
        for idx,choices,y in model.observe(ds,network['weights']):
            ok,pair,labels = choices[method]
            selected = model.base.select(ok,*pair,threshold)
            yield idx,None,{method:selected},labels,y
    reader = Reader(network,spec,method,policy,budget,case)
    def fresh():
        reader.reset()
        return reader
    return check.verify(ds,'api',method,0.,batches(),fresh)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--demo',type=float)
    mode.add_argument('--check',type=Path)
    p.add_argument('--method',choices=model.METHODS,default='broad')
    p.add_argument('--policy',choices=model.POLICIES,default='worst')
    p.add_argument('--budget',choices=model.RATES,default='strict')
    p.add_argument('--lag',type=float,default=.3)
    p.add_argument('--offset',type=float,default=500.)
    p.add_argument('--depth',type=int,choices=range(4),default=0)
    p.add_argument('--count',type=int,default=4)
    p.add_argument('--cache',choices=model.cache.CASES)
    p.add_argument('--model',type=Path,default=model.context.MODEL)
    p.add_argument('--thresholds',type=Path,default=model.MODEL)
    a = p.parse_args()
    if a.policy=='matched' and not (a.check and a.cache):
        p.error('matched is only for verification with a known --cache scenario')
    if a.cache and not a.check:
        p.error('--cache requires --check')
    network = model.context.validate(json.loads(a.model.read_text()))
    spec = model.validate(json.loads(a.thresholds.read_text()),network)
    if a.check:
        case = a.cache or 'original'
        ds = model.repeat.data(a.check,count=a.count,name=model.repeat.LOCAL)
        value = verify(model.cache.variant(ds,case,'local'),network,spec,a.method,a.policy,a.budget,case)
        value['scenario_diagnostic'] = a.policy=='matched'
    else:
        reader = Reader(network,spec,a.method,a.policy,a.budget)
        events = map(json.loads,sys.stdin) if a.demo is None else cached.demo(
            a.demo,a.lag,a.offset,a.depth)
        value = dict(first=stream.replay(reader,events))
    print(json.dumps(value,allow_nan=False))
