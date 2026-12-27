"""Paired control, directional support and availability for sparse references."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import sparse_yaw_trials as study
from .age_results import ratio
from .anchor_floor import targets
from .history_floor import LEVELS
from .history_results import THRESHOLDS,outcomes
from .optical_guard import MODEL,inputs,limits,validate
from .receiver_results import save
from .split_scan_model import owners


def availability(active,ns):
    if ns.ndim!=1 or len(ns)%3 or np.any(ns<0) or ns.sum()!=len(active):
        raise ValueError('bad triplets')
    per = np.bincount(owners(ns)[active],minlength=len(ns)).reshape(-1,3)
    return dict(active_histories=(per>0).sum(1),active_fixes=per.sum(1),
                control_fixes=per[:,0],control_active=(per[:,0]>0).astype(int))


def summarize(r,method,alpha,threshold,panel=study,comparisons=('baseline','yaw','frame','pooled','gated')):
    cases = panel.CASES
    blocks = panel.N//12
    counts = {k:v.reshape(blocks,-1,len(cases)).sum(axis=1) for k,v in r.items()}
    for j,case in enumerate(cases):
        row = dict(case=case,method=method,target=alpha,threshold_m=threshold,blocks=blocks)
        row.update({k:int(v[:,j].sum()) for k,v in counts.items()})
        for name in ('any_excess','control','supported','by6','active_histories','control_active'):
            v = counts[name]
            denom = counts['eligible' if name in ('supported','by6') else 'triplets'][:,j]
            if name=='active_histories':
                denom = 3*denom
            row[name+'_pct'],row[name+'_se'] = ratio(v[:,j],denom)
            for label in comparisons:
                row[name+'_'+label+'_pp'],row[name+'_'+label+'_se'] = ratio(
                    v[:,j]-v[:,cases.index(label)],denom)
        yield row


def results(folder,panel=study,comparisons=('baseline','yaw','frame','pooled','gated')):
    spec = json.loads(MODEL.read_text())
    old = validate(spec)
    meta,rows,x,ns = panel.data(folder)
    packed = inputs(rows,x,ns)
    labels = targets(meta)
    coverage = availability(packed[0]['active'],ns)
    size = np.repeat([panel.design(i,name)[0] for i in range(panel.FIRST,panel.FIRST+panel.N)
                      for name in panel.clips('test')],len(panel.CASES))
    for j,alpha in enumerate(LEVELS):
        for key,d in limits(packed,old,spec,j).items():
            if key not in ('original','retrained','orthogonal'):
                continue
            for threshold in THRESHOLDS:
                r = outcomes(d,ns,labels,size,threshold)
                yield from summarize(dict(r,**coverage),key,alpha,threshold,panel,comparisons)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,results(a.folder))
