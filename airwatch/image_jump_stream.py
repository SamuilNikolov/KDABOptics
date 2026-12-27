"""Replay a calibrated 1 Hz camera check with explicit timestamp sources."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from . import image_epoch_check as check
from . import image_jump as model
from . import image_quality_stream as base


class Reader(base.Reader):
    def __init__(self,models,old,spec,method='direction'):
        if method not in model.METHODS:
            raise ValueError('unknown clock method')
        super().__init__(models,old)
        self.original = old
        self.jump = spec['weights']
        self.screen = method
        self.cut = spec['cuts'][method]['cut']

    def score(self,arrays):
        a,b = model.base.sparse.epoch.compare(*arrays,np.zeros(len(arrays[0]),int),
                                              model.base.geometry.SIGMA,floor=model.base.geometry.FLOOR)
        x = model.base.features(a,b,arrays[0][:,:2],arrays[1])
        return a,model.screens(a,b,x,self.models,self.original,self.jump)[self.screen]


def verify(ds,models,old,spec,channel,method):
    tags,raw,reject,_ = model.fixture(ds,channel,model.SALT)
    arms = model.decisions(ds,tags,spec,models,old)[method]
    flags = iter(reject.tolist()*3)
    class TaggedReader(Reader):
        def report(self,*args):
            return super().report(*args,time_source='unknown' if next(flags) else 'position')
    stats = check.verify_decisions(ds,raw,arms,lambda:TaggedReader(models,old,spec,method))
    if next(flags,None) is not None:
        raise AssertionError('incomplete replay')
    return stats


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--demo',type=float)
    mode.add_argument('--check',type=Path)
    p.add_argument('--channel',choices=model.CHANNELS,default='mixed')
    p.add_argument('--source',choices=base.proxy.SOURCES,default='position')
    p.add_argument('--view',choices=('approach','crossing'),default='crossing')
    p.add_argument('--method',choices=model.METHODS,default='direction')
    p.add_argument('--count',type=int,default=3)
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    models = model.base.band.load_models()
    old = model.source_model()
    spec = model.validate(json.loads(a.model.read_text()))
    if a.check:
        panels = model.base.defense.repeat
        ds = panels.data(a.check,count=a.count,name=panels.JUMP)
        result = verify(ds,models,old,spec,a.channel,a.method)
    else:
        events = map(json.loads,sys.stdin) if a.demo is None else base.demo(a.demo,a.source,a.view)
        reader = Reader(models,old,spec,a.method)
        result = dict(first=base.replay.replay(reader,events))
    print(json.dumps(result,allow_nan=False))
