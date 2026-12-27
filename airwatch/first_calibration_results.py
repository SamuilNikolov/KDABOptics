"""Separate signed coverage, magnitude error and false directional commitments."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import first_calibration as model
from .age_results import ratio
from .receiver_results import save


def selections(panel,obs):
    n = len(obs['indices'])
    yield 'all',np.ones(n,bool)
    if panel=='small':
        for i,case in enumerate(model.small.CASES):
            yield case,obs['case']==i
    else:
        cases = ('short','nominal','long') if panel=='transfer' else ('ordinary','brief','reverse')
        for i,case in enumerate(cases):
            yield case,obs['case']//3==i
    yield 'ahead',obs['floor']>0.
    yield 'behind',obs['floor']<0.
    yield 'fast',obs['speed']>=45.
    yield 'slow',obs['speed']<45.


def outcomes(obs,values):
    lo,mid,hi = values
    if not np.isfinite(values).all() or (lo>mid).any() or (hi<mid).any():
        raise ValueError('invalid prediction')
    y = obs['actual']
    covered = (lo<=obs['low']+1.e-6)&(hi>=obs['high']-1.e-6)
    side = (lo>10.).astype(int)-(hi< -10.).astype(int)
    valid = obs['verified']&(side*y>10.)
    wrong = (side!=0)&~valid
    e = abs(y-mid)
    return dict(covered=covered,width=hi-lo,decisive=side!=0,correct=valid,wrong=wrong,
                quiet=abs(y)<=10.,false_quiet=wrong&(abs(y)<=10.),
                within5=e<=5.,error=e,narrow=hi-lo<=20.)


def report(obs,take,stats,baseline):
    if not take.any():
        raise ValueError('empty selection')
    def blocks(v):
        return np.bincount(obs['seed']//12,v*take,minlength=10)
    denom = blocks(np.ones(len(take)))
    row = dict(issued=int(take.sum()))
    for k,z in stats.items():
        if k in ('width','error'):
            row[k+'_m'] = round(float(z[take].mean()),4)
            diff = baseline[k]-z
            row[k+'_reduction_m'],row[k+'_reduction_se'] = ratio(blocks(diff),100.*denom)
        else:
            row[k] = int(z[take].sum())
            if k in ('covered','correct','wrong','within5'):
                row[k+'_pct'],row[k+'_se'] = ratio(blocks(z),denom)
                diff = z.astype(float)-baseline[k]
                row[k+'_pp'],row[k+'_diff_se'] = ratio(blocks(diff),denom)
    return row


def results(root,spec):
    model.validate(spec)
    for panel in model.PANELS:
        obs = model.extract(root,panel,'test')
        baseline = outcomes(obs,model.intervals(obs,'frozen',spec))
        for key in model.METHODS:
            stats = outcomes(obs,model.intervals(obs,key,spec))
            for subset,take in selections(panel,obs):
                yield dict(panel=panel,subset=subset,method=key,**report(obs,take,stats,baseline))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    p.add_argument('--train',action='store_true')
    a = p.parse_args()
    if a.train:
        model.freeze(a.root,a.model)
    save(a.out,results(a.root,json.loads(a.model.read_text())))
