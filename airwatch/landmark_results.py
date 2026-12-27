"""Paired comparisons against the uncorrected yaw case and no-error camera."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import landmark_trials as study
from .age_results import ratio
from .anchor_floor import targets
from .history_floor import LEVELS
from .history_results import THRESHOLDS,outcomes
from .optical_guard import MODEL,inputs,limits,validate
from .receiver_results import save


def summarize(r,method,alpha,threshold):
    cases = study.CASES
    blocks = study.N//12
    counts = {k:v.reshape(blocks,-1,len(cases)).sum(axis=1) for k,v in r.items()}
    for j,case in enumerate(cases):
        row = dict(case=case,method=method,target=alpha,threshold_m=threshold,blocks=blocks)
        row.update({k:int(v[:,j].sum()) for k,v in counts.items()})
        for name in ('any_excess','control','supported','by6'):
            v = counts[name]
            denom = counts['eligible' if name in ('supported','by6') else 'triplets'][:,j]
            row[name+'_pct'],row[name+'_se'] = ratio(v[:,j],denom)
            for label in ('baseline','yaw','mean'):
                row[name+'_'+label+'_pp'],row[name+'_'+label+'_se'] = ratio(
                    v[:,j]-v[:,cases.index(label)],denom)
        yield row


def results(folder):
    spec = json.loads(MODEL.read_text())
    old = validate(spec)
    meta,rows,x,ns = study.data(folder)
    packed = inputs(rows,x,ns)
    labels = targets(meta)
    size = np.repeat([study.design('test',i,name)[0] for i in range(study.FIRST,study.FIRST+study.N)
                      for name in study.clips('test')],len(study.CASES))
    for j,alpha in enumerate(LEVELS):
        for key,d in limits(packed,old,spec,j).items():
            if key not in ('original','veto','retrained','orthogonal'):
                continue
            for threshold in THRESHOLDS:
                yield from summarize(outcomes(d,ns,labels,size,threshold),key,alpha,threshold)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,results(a.folder))
