"""Attach an empirical displacement interval to an offline first camera alert."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from . import image_band as model
from . import image_band_results as report
from . import image_weight_stream as base


class Reader(base.Reader):
    def __init__(self,models,band,scale='learned',policy='stress'):
        if scale not in model.SCALES or policy not in ('normal','stress'):
            raise ValueError('unknown interval rule')
        self.band = band
        self.choice = scale,policy
        super().__init__(models[1],models[0])

    def score(self,arrays):
        a,screen = super().score(arrays)
        _,z,point = screen
        if self.first is None and screen[0][-1] and abs(z[-1])>self.cut:
            # Recreate only the two-observation motion residuals. No simulator fields.
            _,b = model.sparse.epoch.compare(*arrays,np.zeros(len(arrays[0]),int),
                                            model.weight.geometry.SIGMA,floor=model.weight.geometry.FLOOR)
            x = model.features(a,b,point)[-1:]
            self.radius = next(float(r[0]) for k,p,r in model.bands(x,self.band) if (k,p)==self.choice)
            self.observe(a,b,point)
        return a,screen

    def observe(self,a,b,point):
        """Hook for additional evidence at the first alert, before any later reports."""

    def report(self,*args,**kwargs):
        result = super().report(*args,**kwargs)
        if result is not None:
            x = result['displacement_m']
            result.update(low_m=x-self.radius,high_m=x+self.radius,
                          outside_10m=bool(abs(x)-self.radius>10.))
        return result


def verify(ds,models,band,source,scale,policy):
    data,sample = report.sample(ds,source)
    calls = model.first(data,sample,models)
    errors = []
    expected = []
    for arm in calls:
        radii = next(r for k,p,r in model.bands(arm['x'],band) if (k,p)==(scale,policy))
        expected.extend(zip(arm['issued'],radii,strict=True))
    sequence = iter(expected)
    class CheckedReader(Reader):
        def __init__(self):
            self.issued,self.expected_radius = next(sequence)
            super().__init__(models,band,scale,policy)

        def report(self,*args):
            result = super().report(*args)
            if result is not None:
                errors.append(abs(self.radius-self.expected_radius))
                if not self.issued or not errors[-1]<=1.e-6:
                    raise AssertionError('interval mismatch')
            return result
    stats = base.base.check.verify_decisions(data,sample,calls,CheckedReader)
    stats['max_radius_error_m'] = float(max(errors,default=0.))
    return stats


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--demo',type=float)
    mode.add_argument('--check',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    p.add_argument('--scale',choices=model.SCALES,default='learned')
    p.add_argument('--policy',choices=('normal','stress'),default='stress')
    p.add_argument('--source',choices=report.CHANNELS,default='half')
    p.add_argument('--count',type=int,default=4)
    a = p.parse_args()
    models = model.load_models()
    band = model.validate(json.loads(a.model.read_text()))
    if a.check:
        ds = report.repeat.data(a.check,count=a.count,name=report.repeat.BAND)
        result = verify(ds,models,band,a.source,a.scale,a.policy)
    else:
        events = map(json.loads,sys.stdin) if a.demo is None else base.base.demo(a.demo)
        reader = Reader(models,band,a.scale,a.policy)
        result = dict(first=base.base.stream.replay(reader,events))
    print(json.dumps(result,allow_nan=False))
