"""Optional single-target displacement estimate from local optical and 1 Hz events."""
import argparse
import json
from pathlib import Path

import numpy as np

from .arrival import lines
from .distance_model import decisions,validate,load,MODEL,FIELDS,POLICIES
from .position_stream import tape
from .ray_path import PathMonitor
from .receipt_switch_stream import keyed
from .split_scan import candidates


def select(rows,spec,method):
    if not rows:
        return None
    x = np.array([[r[k] for k in FIELDS] for r in rows],dtype='<f4')
    scores,estimates = decisions(x,spec['models'])[method]
    cut = spec['cuts'][method]
    hit = np.flatnonzero(scores>cut)
    if not len(hit):
        return None
    i = hit[0]
    observed = float(x[i,FIELDS.index('distance')])
    return dict(along_m=float(estimates[i]),unadjusted_m=observed,
                score=float(scores[i]),threshold=cut,method=method,
                development_control_target=spec['alpha'])


class Distance(PathMonitor):
    def __init__(self,spec,mode):
        super().__init__()
        if mode not in POLICIES:
            raise ValueError('unknown distance strategy')
        self.spec,self.mode = validate(spec),mode

    def push(self,fix,camera,now):
        row = super().push(fix,camera,now)
        row['selected'] = select(candidates(self.buffer,self.rays),self.spec,self.mode)
        return row


def replay(events,target,spec,mode='optical'):
    return keyed(events,target,Distance(spec,mode))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--demo',nargs=2,metavar=('CLIP','CASE'))
    src.add_argument('--events',type=Path)
    p.add_argument('--id')
    p.add_argument('--method',choices=POLICIES,default='optical')
    p.add_argument('--model',type=Path,default=MODEL)
    a = p.parse_args()
    if a.events and not a.id:
        p.error('supply a target id with --events')
    spec = load(a.model)
    if a.demo:
        result = replay(tape(*a.demo),'DEMO',spec,a.method)
    else:
        with a.events.open(encoding='utf-8-sig') as f:
            result = replay(lines(f),a.id,spec,a.method)
    print(json.dumps(dict(first_response=result),allow_nan=False))
