"""First four held and extreme seeds. Audit the causal replay against batch output."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from . import bridge_delay as model
from . import bridge_delay_stream as stream
from . import bridge_size_check as reference
from .bridge_mix_results import intervals


def check(ds,delay,prior,old,detectors):
    _,rows,_,ns = ds
    _,first,_ = next(x for x in reference.predictions(rows,ns,detectors,old)
                     if x[0]=='expanded')
    f,_ = model.previous.observations(ds,detectors)
    scores,points = model.predict(f,delay['fit'])
    prev = model.previous.estimates(f,prior['weights'])
    _,lo,hi = next(v for v in intervals(f,prev,prior,old) if v[0]=='envelope')
    index = dict(zip(f['index'],range(len(lo)),strict=True))
    ticks = []
    offset = resolved = gated = 0
    delta = 0.
    for i,n in enumerate(ns):
        k = index.get(i,0)
        method = model.METHODS[k%len(model.METHODS)]
        budget = tuple(model.BUDGETS)[k//len(model.METHODS)%len(model.BUDGETS)]
        rule = stream.First(method,budget,delay=delay,spec=prior,old=old,models=detectors)
        for j in range(offset,offset+n):
            start = perf_counter()
            r = rule.push(rows[j])
            ticks.append((perf_counter()-start)*1000.)
            if r is None:
                continue
            if i not in first or first[i][0]!=j:
                raise ValueError('changed timing')
            if i not in index:
                if r['direction']!='ahead' or 'guard' in r:
                    raise ValueError('changed forward decision')
                delta = max(delta,abs(first[i][1]-r['estimate_m']))
            else:
                cut = delay['cuts'][method][budget]
                score = scores[method][k]
                allowed = bool(score>cut)
                behind = bool(allowed and hi[k]<-10.)
                if (r['guard']['passed']!=allowed or (r['direction']=='behind')!=behind
                        or (r['prior_direction']=='behind')!=(hi[k]<-10.)):
                    raise ValueError('guard mismatch')
                resolved += behind
                gated += int(hi[k]<-10. and not allowed)
                if r['estimate_m']!=(r['candidate_m'] if behind else None):
                    raise ValueError('estimate released despite withholding')
                a = [r['candidate_m'],*r['prior_interval_m'],r['guard']['score'],
                     *(r['delay_alternatives_m'][name] for name in points)]
                b = [prev[stream.previous.PRIMARY][k],lo[k],hi[k],score,
                     *(points[name][k] for name in points)]
                delta = max(delta,float(np.max(np.abs(np.subtract(a,b)))))
            break
        if rule.issued!=(i in first) or delta>1.e-5:
            raise ValueError('different online prediction')
        offset += n
    return dict(histories=len(ns),issued=len(first),backward=len(index),resolved=resolved,
                withheld=gated,max_absolute_difference=delta,calls=len(ticks),
                p95_ms=float(np.percentile(ticks,95)))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    a = p.parse_args()
    detectors = model.base.detectors()
    specs = [m.validate(json.loads(m.MODEL.read_text()))
             for m in (model,model.previous,model.base)]
    for panel in ('held','extreme'):
        ds = model.study.data(a.root,panel)
        part = model.screen.take(ds,np.arange(len(ds[-1])//3)<4*10*9)
        print(json.dumps(dict(panel=panel,**check(part,*specs,detectors)),allow_nan=False),
              flush=True)
