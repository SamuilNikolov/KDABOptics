"""Selective classification of matched state age and spatial changes."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

import numpy as np

from .age_bridge import NAMES,predict
from .age_bridge_fit import observations
from .age_results import ratio
from .age_transfer_trials import FIRST,N,read
from .receiver_results import save
from .revision_trials import clips

RULES = ('positive','strong','calibrated')


def classify(observed,spec):
    if observed is None:
        return {(m,r):False for m in NAMES for r in RULES}
    scores = predict(observed,spec)
    outcome = {}
    for m,v in scores.items():
        positive = v>1.e-7
        outcome[m,'positive'] = positive
        outcome[m,'strong'] = positive and observed['strong']
        outcome[m,'calibrated'] = positive and v>spec['thresholds'][m]
    return outcome


def score(events,direction,spec):
    sign = -1 if direction=='onset' else 1
    def valid(e):
        return bool(e and not e['early'] and e['verified'] and sign*e['first']['estimate']>0.)
    age,spatial,control = (events[k] for k in ('age','spatial','control'))
    both = valid(age) and valid(spatial)
    # A gated control must never rescue a paired spatial response.
    good = valid(spatial) and control is None
    for h,x in observations(events):
        a,b,c = (classify(x[k],spec) for k in ('age','spatial','control'))
        for key in a:
            yield (h,*key),dict(n=1,age_response=age is not None,spatial_response=spatial is not None,
                                control_response=control is not None,valid=good,
                                optical_age=bool(age and x['age']['supported']),
                                optical_spatial=bool(spatial and x['spatial']['supported']),
                                pairs=both,fp=both and a[key],tp=both and b[key],
                                age_called=a[key],control_called=c[key],spatial_called=good and b[key],
                                wrong_sign=bool(spatial and b[key] and sign*spatial['first']['estimate']<=0.))


def report(rows,spec):
    groups = defaultdict(lambda:defaultdict(lambda:defaultdict(int)))
    for row in rows:
        for key,counts in score(row['events'],row['direction'],spec):
            dest = groups[row['case'],row['direction'],*key][row['seed']]
            for label,value in counts.items():
                dest[label] += int(value)
    for (case,direction,h,method,rule),data in sorted(groups.items()):
        if set(data)!=set(range(FIRST,FIRST+N)) or any(v['n']!=len(clips('test')) for v in data.values()):
            raise ValueError('missing timing clusters')
        v = {k:np.array([data[i][k] for i in sorted(data)]) for k in next(iter(data.values()))}
        out = dict(case=case,direction=direction,horizon_s=h,model=method,rule=rule,seeds=N)
        out.update({k:int(x.sum()) for k,x in v.items()})
        for label,numerator,denominator in (
                ('balanced',(v['pairs']+v['tp']-v['fp'])/2.,v['pairs']),
                ('age',v['age_called'],v['n']),('spatial',v['spatial_called'],v['n']),
                ('net',v['spatial_called']-v['age_called'],v['n'])):
            out[label+'_pct'],out[label+'_se_pp'] = ratio(numerator,denominator)
        # Direct paired comparisons on the same clips and timing draws.
        ref = groups[case,direction,h,'linear',rule]
        diff = np.array([(data[i]['tp']-data[i]['fp']-ref[i]['tp']+ref[i]['fp'])/2.
                         for i in sorted(data)])
        out['vs_linear_pp'],out['vs_linear_se_pp'] = ratio(diff,v['pairs'])
        yield out


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('model',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,report(read(a.folder),json.loads(a.model.read_text(encoding='utf8'))))
