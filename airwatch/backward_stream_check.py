"""Compare first alerts of the two streaming policies with the offline calculations."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from . import backward_stream as replay
from . import backward_alternate as paired
from .split_scan_model import owners


def verify(root,spec,reference,budget,seeds=4,*,constrain=False):
    model = replay.model
    anchor = model.study.anchor
    role,start,n = paired.SETS['test']
    if not 0<seeds<=n:
        raise ValueError('invalid verification count')
    name = 'short' if budget=='standard' else 'mixed'
    method = 'constrained' if constrain else 'motion'
    first = len(anchor.META)
    delta = 0.
    ticks = []
    issued = total = 0
    for folder in ('BackwardAge','BackwardAlternate'):
        for seed in range(start,start+seeds):
            ns,raw = anchor.unpack(root/folder/f'{seed}.gz',seed,role)
            ns = ns.astype(int)
            rows = raw[:,first:first+len(model.study.FIELDS)]
            _,_,end,p = next(item for item in model.streams(rows,ns,spec,reference)
                             if item[:2]==(name+'_'+budget,method))
            expected = {}
            for i,j,v in zip(owners(ns)[end],end,p,strict=True):
                expected.setdefault(i,(j,v))
            offset = 0
            total += len(ns)
            for i,count in enumerate(ns):
                rule = replay.First(budget,spec,reference,constrain=constrain)
                for j in range(offset,offset+count):
                    t = perf_counter()
                    result = rule.push(rows[j])
                    ticks.append((perf_counter()-t)*1000.)
                    if result is not None:
                        if i not in expected or expected[i][0]!=j:
                            raise ValueError('first index mismatch')
                        delta = max(delta,abs(result['estimate_m']-expected[i][1]))
                        issued += 1
                        break
                if rule.issued!=(i in expected) or delta>1.e-5:
                    raise ValueError('stream mismatch')
                offset += count
    return dict(budget=budget,method=method,histories=total,calls=len(ticks),issued=issued,
                max_delta_m=delta,p95_ms=float(np.percentile(ticks,95)))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    a = p.parse_args()
    model = replay.model
    spec = model.validate(json.loads(model.MODEL.read_text()))
    ref = model.prior.validate(json.loads(model.prior.MODEL.read_text()))
    for budget in model.BUDGETS:
        print(json.dumps(verify(a.root,spec,ref,budget),allow_nan=False),flush=True)
    print(json.dumps(verify(a.root,spec,ref,'expanded',constrain=True),allow_nan=False))
