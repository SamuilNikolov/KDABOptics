"""Check a locally supplied source label before comparing 1 Hz reports with a camera."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from . import image_epoch_check as check
from . import image_epoch_stream as replay
from . import image_proxy_stream as proxy
from . import image_quality as model
from . import image_weight_stream as base


class SourceReader(base.Reader):
    """Read only timestamps explicitly identified as position measurement times."""
    def __init__(self,models,level,method,cut,*,blind=False):
        self.models = models
        self.screen = method
        self.blind = blind
        self.level = level
        super().__init__(models[1],models[0])
        self.cut = cut

    def report(self,release,api,sample,point,velocity,time_source='unknown'):
        if time_source not in proxy.SOURCES:
            raise ValueError('unrecognized timestamp source')
        tag = sample if self.blind or time_source=='position' else None
        value = super().report(release,api,tag,point,velocity)
        if value is not None:
            value.update(status='candidate',calibration=self.level,method=self.screen)
        return value


class Reader(SourceReader):
    """Calibrated for a stated quality level. A missing source defaults to unknown."""
    def __init__(self,models,spec,level='s99',method='quality',*,blind=False):
        if level not in model.SENSITIVITY or method not in model.METHODS:
            raise ValueError('unknown calibration')
        self.quality = spec['weights']
        super().__init__(models,level,method,spec['cuts'][level][method]['cut'],blind=blind)

    def score(self,arrays):
        a,b = model.sparse.epoch.compare(*arrays,np.zeros(len(arrays[0]),int),
                                         model.geometry.SIGMA,floor=model.geometry.FLOOR)
        x = model.features(a,b,arrays[0][:,:2],arrays[1])
        return a,model.screens(a,b,x,self.models,self.quality)[self.screen]


def demo(amount,source,view):
    if view=='approach':
        yield from proxy.demo(amount,source)
    elif view=='crossing':
        for event in replay.demo(amount,2.8):
            if 'release' in event:
                event['time_source'] = source
            yield event
    else:
        raise ValueError('unknown demonstration')


def verify(ds,models,spec,channel,level,cal,method):
    raw,swapped,u = model.simulate(ds,channel,model.SALT)
    tags,reject,_ = model.filter_source(raw,swapped,u,level)
    arms = model.decisions(ds,tags,spec,models,[cal])[cal,method]
    flags = iter(reject.tolist()*3)
    class TaggedReader(Reader):
        def report(self,*args):
            return super().report(*args,time_source='unknown' if next(flags) else 'position')
    stats = check.verify_decisions(ds,raw,arms,lambda:TaggedReader(
        models,spec,cal,method,blind=level=='blind'))
    if next(flags,None) is not None:
        raise AssertionError('incomplete replay')
    return stats


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--demo',type=float)
    mode.add_argument('--check',type=Path)
    p.add_argument('--level',choices=model.SENSITIVITY,default='s99')
    p.add_argument('--cal',choices=model.SENSITIVITY)
    p.add_argument('--channel',choices=model.CHANNELS,default='mix05')
    p.add_argument('--source',choices=proxy.SOURCES,default='position')
    p.add_argument('--view',choices=('approach','crossing'),default='crossing')
    p.add_argument('--method',choices=model.METHODS,default='quality')
    p.add_argument('--count',type=int,default=3)
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    models = model.band.load_models()
    spec = model.validate(json.loads(a.model.read_text()))
    cal = a.cal or a.level
    if a.check:
        panels = model.defense.repeat
        ds = panels.data(a.check,count=a.count,name=panels.QUALITY)
        result = verify(ds,models,spec,a.channel,a.level,cal,a.method)
    else:
        events = map(json.loads,sys.stdin) if a.demo is None else demo(a.demo,a.source,a.view)
        reader = Reader(models,spec,cal,a.method,blind=a.level=='blind')
        result = dict(first=replay.replay(reader,events))
    print(json.dumps(result,allow_nan=False))
