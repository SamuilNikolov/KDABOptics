"""Adjust metres only after the frozen optical blend has already responded."""
import argparse
import json
from pathlib import Path

import numpy as np

from .arrival import lines
from .distance_model import choose,features,load,MODEL,predict,validate
from .position_stream import tape
from .ray_path import PathMonitor
from .receipt_switch_stream import keyed
from .scan_transfer_results import frozen
from .split_scan import candidates,FIELDS
from .split_scan_model import LEVELS,scores

METHODS = ('original','guard','always','bounded','motion','linear','agree')
GAIN = .10


def blend(x,spec):
    s = scores(x,spec['weights'])['blend']
    return s,spec['cut']['blend'][LEVELS.index(.02)]


def estimates(x,spec):
    valid,d,motion,full = features(x)
    if not valid.all():
        raise ValueError('linked optical candidates required')
    p = predict(full,spec['models']['optical'])
    best,amount = choose(d,p)
    gain = best-p[:,0]
    other = predict(motion,spec['models']['motion'])
    _,k = choose(d,other)
    _,small = choose(d,p,6.)
    _,linear = choose(d,predict(full,spec['models']['linear']))
    guard = gain>=GAIN
    agree = guard & (abs(k-amount)<=4.)
    options = dict(original=d,guard=np.where(guard,amount,d),always=amount,bounded=small,
                   motion=k,linear=linear,agree=np.where(agree,amount,d))
    sign = np.sign(x[:,FIELDS.index('distance')])
    return {name:sign*z for name,z in options.items()},gain


class Fixed(PathMonitor):
    def __init__(self,spec,mode):
        super().__init__()
        if mode not in METHODS:
            raise ValueError('unknown adjustment')
        self.spec,self.mode,self.detector = validate(spec),mode,frozen()

    def push(self,fix,camera,now):
        row = super().push(fix,camera,now)
        row['selected'] = None
        rows = candidates(self.buffer,self.rays)
        if rows:
            x = np.array([[r[k] for k in FIELDS] for r in rows],dtype='<f4')
            s,cut = blend(x,self.detector)
            passed = np.flatnonzero(s>cut)
            if len(passed):
                i = int(passed[0])
                values,gain = estimates(x[i:i+1],self.spec)
                row['selected'] = dict(along_m=float(values[self.mode][0]),
                    unadjusted_m=float(values['original'][0]),blend_score=float(s[i]),
                    blend_threshold=cut,optical_gain=float(gain[0]),method=self.mode)
        return row


def replay(events,target,spec,method='guard'):
    return keyed(events,target,Fixed(spec,method))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--demo',nargs=2,metavar=('CLIP','CASE'))
    src.add_argument('--events',type=Path)
    p.add_argument('--id')
    p.add_argument('--method',choices=METHODS,default='guard')
    p.add_argument('--model',type=Path,default=MODEL)
    a = p.parse_args()
    if a.events and not a.id:
        p.error('supply target id')
    weights = load(a.model)
    if a.demo:
        result = replay(tape(*a.demo),'DEMO',weights,a.method)
    else:
        with a.events.open(encoding='utf-8-sig') as f:
            result = replay(lines(f),a.id,weights,a.method)
    print(json.dumps(dict(first_response=result),allow_nan=False))
