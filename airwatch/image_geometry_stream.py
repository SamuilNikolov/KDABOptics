"""Local geometry replay with the same input fields as image_epoch_stream."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from . import image_epoch_check as check
from . import image_epoch_stream as stream
from . import image_geometry as model
from . import image_geometry_trials as repeat


class Reader(stream.Reader):
    def __init__(self,spec,method='kinematic',policy='nominal'):
        if method not in model.METHODS or policy not in model.POLICIES:
            raise ValueError('unknown geometry policy')
        self.weights = model.validate(spec)['weights']
        self.cut = spec['cuts'][method][policy]
        self.method = method
        self.reset()

    def score(self,arrays):
        a,b = model.epoch.compare(*arrays,np.zeros(len(arrays[0]),int),
                                  model.SIGMA,floor=model.FLOOR)
        return a,model.screens(a,b,self.weights)[self.method]


def demo(amount,lag,*,offset=250.,clock_step=0.):
    """Exact approach geometry with one hidden latency transition and a sample clock step."""
    if not np.isfinite([amount,lag,offset,clock_step]).all() or not 0.<=lag<=4.8:
        raise ValueError('bad geometry demo')
    for event in stream.demo(0.,lag):
        if 'arrival' in event:
            p = np.array([-2400.+70.*(event['t']-6.),offset,35.])
            event['objects'] = [[*map(float,p/np.linalg.norm(p)),1]]
        else:
            active = event['api']>=6.
            x = -2400.+70.*(event['sample']-6.)+(amount if active else 0.)
            event.update(point=[x,offset,35.],velocity=[70.,0.,0.])
            if active:
                event['sample'] += clock_step
        yield event


def verify(ds,spec,method,policy,source):
    batches = model.batches(ds,source,spec['weights'])
    return check.verify(ds,source,method,spec['cuts'][method][policy],batches,
                        lambda:Reader(spec,method,policy))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--demo',type=float,help='signed shift in metres')
    mode.add_argument('--check',type=Path,help='verify the repeat archive against batch decisions')
    p.add_argument('--method',choices=model.METHODS,default='kinematic')
    p.add_argument('--policy',choices=model.POLICIES,default='nominal')
    p.add_argument('--lag',type=float,default=2.8)
    p.add_argument('--offset',type=float,default=250.)
    p.add_argument('--clock-step',type=float,default=0.)
    p.add_argument('--count',type=int,default=4)
    p.add_argument('--source',choices=model.CLOCKS,default='ms50')
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    spec = model.validate(json.loads(a.model.read_text()))
    if a.check:
        result = verify(repeat.data(a.check,count=a.count),spec,a.method,a.policy,a.source)
    else:
        reader = Reader(spec,a.method,a.policy)
        events = (map(json.loads,sys.stdin) if a.demo is None else
                  demo(a.demo,a.lag,offset=a.offset,clock_step=a.clock_step))
        result = dict(first=stream.replay(reader,events))
    print(json.dumps(result,allow_nan=False))
