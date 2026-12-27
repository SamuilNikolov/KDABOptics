"""Compare first-candidate withholding policies under hidden processing delay."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import bridge_delay as model
from . import bridge_mix_results as mix
from . import bridge_size_results as earlier
from .age_results import ratio
from .receiver_results import save

study = model.study


def masks(panel):
    if panel in mix.study.SETS:
        yield from mix.masks()
        return
    role,start,n = study.SETS[panel]
    age = np.repeat([study.design(panel,seed,name)[2] for seed in range(start,start+n)
                     for name in study.clips(role)],9)
    i = np.arange(len(age))
    yield 'all',i>=0
    if panel=='held':
        for a,b in study.AGES:
            yield f'age_{a}_{b}',(age>=a)&(age<b)
    for j,key in enumerate(study.CASES):
        yield key,i%9==j
    for j,(a,b) in enumerate(study.broad.BINS):
        yield f'{int(a)}_{int(b)}',i//90%4==j


def outcomes(f,t,status,call,p):
    """Count support only when even the raw paired control stayed quiet."""
    def arm(z,j):
        out = np.zeros_like(f['issued'])
        out[f['index']] = z
        return out[j::3]
    valid = call&status['supported']
    eligible = arm(call&status['correct'],2)
    healthy = ~arm(call,0)
    return dict(control=arm(call,0),supported=arm(valid,2),
                verified=eligible,paired=eligible&healthy,
                precise=arm(valid&(abs(p-t['y'])<=5.)&(p< -10.),2))


def measure(f,t,s,call,p,counts,mask):
    def blocks(x):
        return x.reshape(10,-1).sum(1)
    def totals(x):
        return blocks(np.bincount(s['group'],weights=x,minlength=len(mask))*mask)
    active = totals(call)
    eligible = totals(call&s['supported'])
    err = abs(p-t['y'])
    out = dict(n=int(mask.sum()),issued=int(mask[s['group']].sum()),
               raw_controls=int((mask&s['controls']).sum()),
               resolved=int(active.sum()),wrong=int(totals(call&~s['correct']).sum()),
               groups=int(mask.reshape(-1,9).any(1).sum()),
               groups_hit=int((mask&counts['control']).reshape(-1,9).any(1).sum()))
    for k,v in counts.items():
        out[k] = int((mask&v).sum())
        out[k+'_pct'],out[k+'_se'] = ratio(blocks(mask&v),blocks(mask))
    out['mae_m'],out['mae_se'] = ratio(totals(err*call),100.*active)
    out['supported_mae_m'],out['supported_mae_se'] = ratio(
        totals(err*call*s['supported']),100.*eligible)
    return out


def gates(f,scores,cuts,hi):
    yield 'envelope','prior',hi< -10.
    span = f['speed']
    for cap in (2.8,3.6,4.8,6.):
        if cap>2.8:
            yield 'padded',str(cap),hi+(cap-2.8)*span< -10.
        yield 'both',str(cap),scores['both']>cap
    for method,settings in cuts.items():
        for name,cut in settings.items():
            yield method,name,scores[method]>cut
            yield method+'_guard',name,(scores[method]>cut)&(hi< -10.)


def evaluate(root,spec,panels):
    detectors = model.base.detectors()
    old = model.base.validate(json.loads(model.base.MODEL.read_text()))
    prior = model.previous.validate(json.loads(model.previous.MODEL.read_text()))
    decisions,deltas,amounts,transfer = [],[],[],[]
    previous_counts = {}
    if len(set(panels))!=len(panels):
        raise ValueError('duplicate panel')
    if 'extreme' in panels and ('held' not in panels or panels.index('extreme')<panels.index('held')):
        raise ValueError('evaluate matched held first')
    for panel in panels:
        module = mix.study if panel in ('tail','uniform') else study
        ds = module.data(root,panel)
        f,t = model.previous.observations(ds,detectors)
        s = earlier.flags(f,t)
        scores,points = model.predict(f,spec['fit'])
        previous = model.previous.estimates(f,prior['weights'])
        hi = next(b for k,a,b in mix.intervals(f,previous,prior,old) if k=='envelope')
        ref = previous[mix.replay.PRIMARY]
        baseline = outcomes(f,t,s,hi< -10.,ref)
        subsets = list(masks(panel))
        for key,p in dict(pooled=ref,**points).items():
            for subset,mask in subsets:
                row = earlier.aggregate(f,t,s,mask,p,ref)
                amounts.append(dict(panel=panel,method=key,subset=subset,**row))
        for method,policy,call in gates(f,scores,spec['cuts'],hi):
            # Keep a common point for the screen comparison.
            counts = outcomes(f,t,s,call,ref)
            if panel=='held':
                previous_counts[method,policy] = counts
            for subset,mask in subsets:
                keys = dict(panel=panel,method=method,policy=policy,subset=subset)
                decisions.append(dict(**keys,**measure(f,t,s,call,ref,counts,mask)))
                deltas.append(dict(**keys,**mix.differences(counts,baseline,mask)))
                if panel=='extreme':
                    a = previous_counts[method,policy]
                    changes = mix.differences(counts,a,mask)
                    if subset=='normal' and any(changes[k+'_added'] or changes[k+'_lost'] for k in a):
                        raise ValueError('unmodified timing case changed')
                    transfer.append(dict(**keys,**changes))
    return decisions,deltas,amounts,transfer


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('pairs',type=Path)
    p.add_argument('amounts',type=Path)
    p.add_argument('transfer',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    p.add_argument('--panels',nargs='+',choices=('uniform','tail','held','extreme'),
                   default=('uniform','tail','held','extreme'))
    a = p.parse_args()
    weights = model.validate(json.loads(a.model.read_text()))
    paths = (a.out,a.pairs,a.amounts,a.transfer)
    if len(set(paths))!=4 or any(path.exists() for path in paths):
        p.error('supply four fresh filenames')
    for path,rows in zip(paths,evaluate(a.root,weights,a.panels),strict=True):
        if rows:
            save(path,rows)
