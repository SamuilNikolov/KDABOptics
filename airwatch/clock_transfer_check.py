"""Compare first-candidate replay with vectorized transfer predictions."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from . import clock_transfer as model
from . import clock_transfer_stream as stream
from .bridge_size_check import predictions


def verify(ds,configs,spec):
    _,baseline,prior,old,detectors = configs
    _,rows,_,ns = ds
    _,first,_ = next(k for k in predictions(rows,ns,detectors,old) if k[0]=='expanded')
    f,_ = model.delay.previous.observations(ds,detectors)
    allowed = model.span(f,prior,old)
    choices = {k:(z,p) for k,z,p in model.alternatives(f,spec['weights'],baseline)}
    idx = dict(zip(f['index'],range(len(allowed)),strict=True))
    ticks = []
    offset = passed = 0
    delta = 0.
    for i,n in enumerate(ns):
        j = idx.get(i,0)
        method = model.SOURCES[j%len(model.SOURCES)]
        unit = j//len(model.SOURCES)
        budget = model.BUDGETS[unit%2]
        cal = ('nominal','worst')[unit//2%2]
        rule = stream.First(method,budget,cal,training=spec,models=detectors,spec=prior,old=old)
        for h in range(offset,offset+n):
            start = perf_counter()
            result = rule.push(rows[h])
            ticks.append((perf_counter()-start)*1000.)
            if result is None:
                continue
            if i not in first or h!=first[i][0]:
                raise ValueError('online first index mismatch')
            if i in idx:
                z,p = choices[method]
                cut = stream.threshold(spec,method,budget,cal)
                screen = bool(allowed[j] and z[j]>cut)
                behind = bool(screen and p[j]<-10.)
                if (screen!=result['screen_passed'] or behind!=(result['direction']=='behind')
                        or result['estimate_m']!=(result['candidate_m'] if behind else None)):
                    raise ValueError('wrong resolution')
                passed += int(behind)
                delta = max(delta,abs(result['candidate_m']-p[j]),abs(result['score']-z[j]))
            else:
                if result['direction']!='ahead':
                    raise ValueError('forward decision changed')
                delta = max(delta,abs(result['estimate_m']-first[i][1]))
            break
        if rule.issued!=(i in first) or delta>1.e-5:
            raise ValueError('stream mismatch')
        offset += n
    return dict(histories=len(ns),backward=len(idx),accepted=passed,issued=len(first),
                max_delta=delta,calls=len(ticks),p95_ms=float(np.percentile(ticks,95)))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    a = p.parse_args()
    spec = model.validate(json.loads(model.MODEL.read_text()))
    configs = model.watch.models()
    for panel in ('partial','switch'):
        ds = model.study.data(a.root,panel)
        part = model.delay.screen.take(ds,np.arange(len(ds[-1])//3)<4*10*9)
        print(json.dumps(dict(panel=panel,**verify(part,configs,spec)),allow_nan=False),flush=True)
