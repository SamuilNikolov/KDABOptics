"""Replay the first four seeds per test using a shifted clock and explicit final tick."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from . import bridge_review as model
from . import bridge_review_stream as stream
from .bridge_mix_results import intervals

delay = model.delay


def verify(ds,spec,base,ref,old,detectors):
    f,_ = delay.previous.observations(ds,detectors)
    prior = delay.predict(f,base['fit'])
    meta,rows,_,ns = ds
    p = delay.previous.estimates(f,ref['weights'])
    hi = next(b for k,a,b in intervals(f,p,ref,old) if k=='envelope')
    target = {}
    for key,view in model.views(ds,f):
        for method in model.ABLATIONS:
            w = spec['fits'][key][method]
            target[key,method] = view['count'],*model.predict(f,view,method,w,prior)
    ticks = []
    delta = 0.
    offsets = np.r_[0,ns.cumsum()]
    revised = 0
    for k,i in enumerate(f['index']):
        method = model.ABLATIONS[k%len(model.ABLATIONS)]
        budget = ('one_per_thousand','five_per_thousand')[k//len(model.ABLATIONS)%2]
        rule = stream.Review(method,budget,spec=spec,delay=base,models=detectors,spec_range=ref,old=old)
        results = []
        # Absolute epoch and true comparison offset are deliberately unavailable.
        # Unlinked rows terminate follow-up. The archive stores no release clock for them.
        clock = 1.e5
        for j in range(offsets[i],offsets[i+1]):
            if rows[j,0]:
                clock = 1.e5+meta[j,0]-meta[f['end'][k],0]
            t = perf_counter()
            events = rule.push(rows[j],clock,rows[j,2])
            ticks.append((perf_counter()-t)*1000.)
            if events and not results and j!=f['end'][k]:
                raise ValueError('first comparison mismatch')
            results.extend(events)
        results.extend(rule.advance(max(clock,1.e5+7.)))
        if len(results)!=4:
            raise ValueError('incomplete deadline history')
        for r in results[1:]:
            key = str(r['horizon_s'])
            n,s,a,b = target[key,method]
            cuts = (spec['fits'][key][method]['cuts'] if n[k] else base['cuts']['motion'])
            expected = (s[k]>cuts[budget]) and hi[k]<-10.
            if (r['added_fixes']!=n[k] or (r['direction']=='behind')!=expected
                    or r['initial_decision_s']!=1.e5 or r['decision_s']<r['cutoff_s']):
                raise ValueError('revision mismatch')
            delta = max(delta,abs(s[k]-r['score']),abs(a[k]-r['network_candidate_m']),
                        abs(b[k]-r['huber_candidate_m']))
            revised += int(n[k]>0)
    if delta>1.e-5:
        raise ValueError('amount mismatch')
    return dict(histories=len(f['index']),revisions=3*len(f['index']),updated=revised,
                max_error=delta,calls=len(ticks),p95_ms=float(np.percentile(ticks,95)))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    args = parser.parse_args()
    specs = [m.validate(json.loads(m.MODEL.read_text()))
             for m in (model,delay,delay.previous,delay.base)]
    for panel in ('held','extreme'):
        data = delay.study.data(args.root,panel)
        part = delay.screen.take(data,np.arange(len(data[-1])//3)<4*10*9)
        print(json.dumps(dict(panel=panel,**verify(part,*specs,delay.base.detectors())),
                         allow_nan=False),flush=True)
