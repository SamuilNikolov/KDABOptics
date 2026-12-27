"""Replay verification and matched control audit for the fixed first-alert study."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from . import bridge_size as model
from . import bridge_size_stream as stream
from .split_scan_model import owners


def controls(root):
    a,b = [model.study.data(root,k) for k in ('held','large')]
    ns,m = a[-1],b[-1]
    if not np.array_equal(ns[::3],m[::3]):
        raise ValueError('different control counts')
    ia,ib = owners(ns)%3==0,owners(m)%3==0
    for x,y in zip(a[:2],b[:2],strict=True):
        if not np.array_equal(x[ia],y[ib]):
            raise ValueError('different unshifted history')
    return dict(controls=len(ns)//3,observations=int(ia.sum()))


def predictions(rows,ns,models,spec):
    orders = dict(standard=('short_standard','bridge'),expanded=('short_expanded','bridge'),
                  guard=('mixed_expanded','constrained'))
    who = owners(ns)
    decisions = {}
    for mode,key,end,pt in model.screen.streams(rows,ns,*models):
        if (mode,key) in orders.values():
            first = {}
            for i,j,p in zip(who[end],end,pt,strict=True):
                first.setdefault(i,(j,p))
            decisions[mode,key] = first
    for policy,f in model.extract((None,rows,None,ns),models):
        first = decisions[orders[policy]]
        negative = [i for i,(_,p) in first.items() if p<0.]
        if (len(first)!=int(f['issued'].sum()) or negative!=list(f['index'])
                or [first[i][0] for i in negative]!=list(f['end'])):
            raise ValueError('changed first candidates')
        points,w = model.estimates(f,spec['fit'][policy])
        a,b = model.envelope(f,points['projected'],w,spec['calibration'][policy])
        data = np.column_stack((points['projected'],a,b,*(points[k] for k in model.METHODS[:-1])))
        yield policy,first,dict(zip(negative,data,strict=True))


def verify(ds,models,spec):
    _,rows,_,ns = ds
    for policy,first,amounts in predictions(rows,ns,models,spec):
        ticks = []
        offset = 0
        delta = 0.
        for i,count in enumerate(ns):
            rule = stream.First(policy,models=models,spec=spec)
            for j in range(offset,offset+count):
                t = perf_counter()
                result = rule.push(rows[j])
                ticks.append((perf_counter()-t)*1000.)
                if result is None:
                    continue
                if i not in first or first[i][0]!=j:
                    raise ValueError('changed streaming decision')
                point = result['estimate_m']
                if i in amounts:
                    prediction = [point,*result['interval_m'],*result['alternatives_m'].values()]
                    delta = max(delta,float(np.max(np.abs(amounts[i]-prediction))))
                else:
                    if result['direction']!='ahead':
                        raise ValueError('changed forward direction')
                    delta = max(delta,abs(first[i][1]-point))
                break
            if rule.issued!=(i in first) or delta>1.e-5:
                raise ValueError('streaming mismatch')
            offset += count
        yield dict(policy=policy,histories=len(ns),calls=len(ticks),max_delta_m=delta,
                   issued=len(first),backward=len(amounts),p95_ms=float(np.percentile(ticks,95)))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    a = p.parse_args()
    print(json.dumps(controls(a.root)),flush=True)
    models = model.detectors()
    spec = model.validate(json.loads(model.MODEL.read_text()))
    ds = model.study.data(a.root,'held')
    subset = model.screen.take(ds,np.arange(len(ds[-1])//3)<4*10*9)
    for row in verify(subset,models,spec):
        print(json.dumps(row,allow_nan=False),flush=True)
