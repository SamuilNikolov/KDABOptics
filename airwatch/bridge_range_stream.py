"""Compare amount priors without changing the optical and 1 Hz alert time."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from . import bridge_range as model
from . import bridge_size_stream as parent
from .arrival import lines
from .bridge_range_results import radius

PRIMARY = 'pooled_elapsed'
COMPARE = ('midpoint','motion','original_projected','wide_elapsed','pooled_full')


def conservative(f,point,span,allowance):
    """Union of the age envelope and the larger of two calibrated group radii."""
    lower = f['level']-f['unit']*span
    upper = f['edge']+f['unit']*span
    return np.minimum(lower,point-allowance),np.maximum(upper,point+allowance)


class First(parent.First):
    def __init__(self,*,models=None,spec=None,old=None):
        super().__init__('expanded',models=models,spec=old)
        if spec is None:
            spec = model.validate(json.loads(model.MODEL.read_text()))
        self.range_weights = spec['weights']
        self.allowance = radius(spec,PRIMARY,'worst','group')

    def resolve(self,f):
        p = model.estimates(f,self.range_weights)
        value = p[PRIMARY]
        lo,hi = conservative(f,value,self.calibration['physical'],self.allowance)
        return dict(direction='behind' if hi[0]< -10. else 'unresolved',
                    estimate_m=float(value[0]),interval_m=[float(lo[0]),float(hi[0])],
                    policy=self.policy,method=PRIMARY,linked_fixes=len(self.history),
                    alternatives_m={k:float(p[k][0]) for k in COMPARE})


class Replay(parent.previous.source.Replay):
    def __init__(self,target):
        super().__init__(target)
        self.rule = First()


def demo(amount,delay):
    """Vary the position only, preserving the exact same optical observations."""
    from sitegeo import enu,llh
    if not np.isfinite(amount) or abs(amount)>210.:
        raise ValueError('choose a displacement within 210 m')
    for event in parent.previous.demo(0.,delay):
        if event['kind']=='report' and event['data']['position_t']>=8.:
            row = event['data']
            p = enu(row['lon'],row['lat'],row['h'])
            row['lon'],row['lat'],row['h'] = llh(p+np.array([amount,0.,0.])).tolist()
        yield event


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--demo',type=float)
    src.add_argument('--events',type=Path)
    p.add_argument('--delay',type=float,help='additional processing seconds in the demo')
    p.add_argument('--id')
    a = p.parse_args()
    if a.events and (not a.id or a.delay is not None):
        p.error('supply --id and omit --delay for recorded observations')
    replay = Replay(a.id if a.events else 'DEMO')
    def emit(events):
        for result in replay.run(events):
            print(json.dumps(result,allow_nan=False),flush=True)
        if not replay.rule.issued:
            print(json.dumps(dict(kind='no_candidate',pending=len(replay.pending))))
    if a.demo is not None:
        emit(demo(a.demo,.8 if a.delay is None else a.delay))
    elif str(a.events)=='-':
        emit(lines(sys.stdin))
    else:
        with a.events.open(encoding='utf-8-sig') as f:
            emit(lines(f))
