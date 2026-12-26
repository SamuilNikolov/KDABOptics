"""Fit single-history and paired logistic losses using development clips only."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path

import numpy as np

from .age_bridge import BASE,LEARNED,NAMES,observe,predict,vector
from .matched_age_trials import SPLITS,read
from .revision_trials import clips

FIRST,N = SPLITS['train']
CUT = FIRST+54


def observations(events):
    for j,h in ((0,0.),(2,3.5)):
        yield h,{key:observe(e['first'],e['updates'][j],e['audit']) if e is not None else None
                 for key,e in events.items() if key in ('spatial','age','control')}


def solve(pairs,method):
    if method not in LEARNED or len(pairs)<20:
        raise ValueError('expected a recognized model and at least 20 pairs')
    a,b = (np.stack([vector(x,method!='velocity') for x in side])
           for side in zip(*pairs,strict=True))
    scale = np.maximum(np.vstack((a,b)).std(axis=0),.1)
    a,b = (np.clip(x/scale,-4.,4.) for x in (a,b))
    # Signed features. Minimizing log(1+exp(-margin)) fits age as negative
    # and spatial as positive. Add a matched difference only at training.
    minus = np.column_stack((-a,-np.ones(len(a))))
    plus = np.column_stack((b,np.ones(len(b))))
    design = np.vstack((minus,plus,plus+minus)) if method=='paired' else np.vstack((minus,plus))
    penalty = np.eye(design.shape[1])*.01*len(design)
    penalty[-1,-1] = 0.
    beta = np.zeros(design.shape[1])
    for _ in range(50):
        wrong = 1./(1.+np.exp(np.clip(design@beta,-35.,35.)))
        hess = (design.T*(wrong*(1.-wrong)))@design+penalty
        step = np.linalg.solve(hess,design.T@wrong-penalty@beta)
        beta += step
        if max(abs(step))<1.e-8:
            break
    if not np.isfinite(beta).all():
        raise ValueError('invalid coefficients')
    return dict(scale=scale.tolist(),weights=beta[:-1].tolist(),intercept=float(beta[-1]))


def train(rows):
    pairs = []
    calibration = defaultdict(list)
    for r in rows:
        seed,name = r['seed'],r['name']
        if name not in clips('train') or not FIRST<=seed<FIRST+N:
            raise ValueError('only matched development inputs allowed')
        events = r['events']
        if seed<CUT:
            if any(events[k] is None or events[k]['early'] or not events[k]['verified']
                   or events[k]['first']['estimate']>=0. for k in ('age','spatial')):
                continue
            for _,out in observations(events):
                pairs.append((out['age'],out['spatial']))
        else:
            # Keep quiet histories. Any age response, regardless of sign,
            # verification status or horizon, can cause a calibration error.
            group = calibration[seed,name]
            if events['age'] is not None:
                for _,out in observations({'age':events['age']}):
                    group.append(out['age'])
    expected = (FIRST+N-CUT)*len(clips('train'))
    if len(calibration)!=expected:
        raise ValueError('incomplete calibration set')
    spec = dict(version=1,base=list(BASE),pairs=len(pairs),histories=expected,
                models={name:solve(pairs,name) for name in LEARNED})
    maxima = [[predict(x,spec) for x in group] for group in calibration.values()]
    # A finite-sample order statistic. Scores must strictly exceed the
    # threshold. The distribution shift in the replication can break it.
    index = math.ceil(.98*(1+expected))-1
    spec['thresholds'] = {m:float(sorted(max([0.]+[s[m] for s in group])
                                            for group in maxima)[index]) for m in NAMES}
    return spec


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('matched',type=Path)
    p.add_argument('model',type=Path)
    a = p.parse_args()
    result = train(read(a.matched,'train'))
    with a.model.open('x',encoding='utf8',newline='\n') as f:
        json.dump(result,f,allow_nan=False,indent=2)
        f.write('\n')
    print(result['pairs'],result['histories'],result['thresholds'])
