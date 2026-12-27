"""Local sparse sample-time replay. Missing tags never become API timestamps."""
import argparse
import json
from pathlib import Path
import sys

from . import image_epoch_check as check
from . import image_epoch_stream as stream
from . import image_geometry_stream as base
from . import image_geometry_trials as repeat
from . import image_sparse as model


class Reader(base.Reader):
    """Remember the last timestamped report, including its frozen optical match."""

    def __init__(self,spec,method='logistic'):
        if method not in model.METHODS:
            raise ValueError('unknown sparse reader')
        super().__init__(spec,method,model.METHODS[method])

    def reset(self):
        super().reset()
        self.last_report = None

    def frame(self,arrival,t,objects):
        if self.last_report is not None and arrival==self.last_report[0]:
            raise ValueError('deliver tied frames before reports')
        super().frame(arrival,t,objects)

    def report(self,release,api,sample,point,velocity):
        if self.last_report is not None:
            if release<=self.last_report[0] or api<=self.last_report[1]:
                raise ValueError('reports must advance in release and API order')
        saved = self.previous
        result = super().report(release,api,sample,point,velocity)
        self.last_report = (release,api)
        if sample is None or sample>release:
            # The event advanced wall time but supplies no usable position epoch.
            self.previous = saved
        return result


def demo(amount,lag=2.8):
    for e in base.demo(amount,lag):
        if e.get('api') in (5,6):
            e['sample'] = None
        yield e


def verify(ds,spec,source,method):
    sample = model.channel(ds,source)
    decisions = model.decisions(ds,sample,'bridge',spec)[method]
    return check.verify_decisions(ds,sample,decisions,lambda:Reader(spec,method))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--demo',type=float,help='signed shift in metres')
    mode.add_argument('--check',type=Path,help='verify offline timing panel')
    p.add_argument('--method',choices=model.METHODS,default='logistic')
    p.add_argument('--source',choices=model.SCENARIOS,default='half')
    p.add_argument('--count',type=int,default=4)
    p.add_argument('--lag',type=float,default=2.8)
    a = p.parse_args()
    spec = model.geometry.validate(json.loads(model.geometry.MODEL.read_text()))
    if a.check:
        data = repeat.data(a.check,count=a.count,name=repeat.SPARSE)
        result = verify(data,spec,a.source,a.method)
    else:
        events = map(json.loads,sys.stdin) if a.demo is None else demo(a.demo,a.lag)
        result = dict(first=stream.replay(Reader(spec,a.method),events))
    print(json.dumps(result,allow_nan=False))
