"""Matched 1 Hz sensitivity to cached positions with and without duplicate suppression."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_epoch_results as report
from . import image_geometry_results as geometry
from . import image_geometry_trials as repeat
from . import image_triple as model
from .receiver_results import save

CHALLENGES = ('original','stale_pair','stale_position','dedup_pair','dedup_position')


def challenge(ds,name):
    if name not in CHALLENGES:
        raise ValueError('unknown cache experiment')
    if name=='original':
        return ds
    lengths,ns,c,r = ds
    idx = np.repeat(np.arange(len(ns)),ns)
    prev = np.maximum(np.arange(len(idx))-1,0)
    frozen = (idx==idx[prev])&(r[:,0]>=5.)&(r[:,0]<11.5)
    old = np.where(frozen,prev,np.arange(len(idx)))
    x = r[old].copy()
    x[:,:2] = r[:,:2]
    if name.endswith('position'):
        x[:,5:8] = r[:,5:8]
    if name.startswith('dedup'):
        def mask(s):
            position = x[:,2:5]+s*x[:,16:19]
            return (idx!=idx[prev])|np.any(position!=position[prev],axis=1)|(np.arange(len(idx))==0)
        keep = mask(0.)
        if not all(np.array_equal(keep,mask(s)) for s in model.ARM):
            raise ValueError('different duplicate schedules')
        x = x[keep]
        ns = np.bincount(idx[keep],minlength=len(ns))
    return lengths,ns,c,x


def predict(ds,spec):
    results = {}
    for idx,ok,x,labels,y in model.arms(ds):
        scores = model.evidence(x[ok],spec['weights'])
        for method,pair in scores.items():
            for policy,cut in spec['cuts'][method].items():
                screen = model.select(ok,*pair,cut)
                entry = report.first(len(ds[1]),idx,screen,labels,y,method,0.,ds[3][:,0])
                results.setdefault((method,policy),[]).append(entry)
    return {k:report.outcomes(v) for k,v in results.items()}


def evaluate(root,spec):
    rows,pairs = [],[]
    with repeat.registered() as key:
        groups = list(report.masks(key))
    ds = repeat.data(root)
    baseline = None
    for name in CHALLENGES:
        sample = challenge(ds,name)
        estimates = predict(sample,spec)
        if name=='original':
            baseline = estimates
        for (method,policy),out in estimates.items():
            keys = dict(cache=name,method=method,policy=policy)
            for group,mask in groups:
                if name!='original' and group not in ('all','A320neo','DA62'):
                    continue
                rows.append(dict(**keys,subset=group,**report.summarize(out,mask)))
            for ref,o in [('clean',baseline[method,policy]),('history',estimates['history',policy]),
                          ('motion',estimates['motion',policy])]:
                pairs.append(dict(**keys,reference=ref,**geometry.paired(out,o)))
        print(name,len(sample[3]),len(rows),flush=True)
    return rows,pairs


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('pairs',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    if a.out==a.pairs or a.out.exists() or a.pairs.exists():
        p.error('use fresh paths')
    spec = model.validate(json.loads(a.model.read_text()))
    for path,rows in zip((a.out,a.pairs),evaluate(a.root,spec),strict=True):
        save(path,rows)
