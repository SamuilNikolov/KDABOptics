"""Matched control failures and useful first corrections across timing interfaces."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import transient_guard as model
from .age_results import ratio
from .anchor_floor import targets
from .receiver_results import save
from .split_scan_model import owners

PANELS = ('cross','stress','api','transfer','small','dynamic','ramp','cancel')


def cases(panel):
    if panel=='cross':
        return tuple('_'.join(k) for k in model.cross.CASES)
    if panel=='stress':
        return model.stress.CASES
    if panel=='transfer':
        return tuple('_'.join(k) for k in model.api.band.transfer.CASES)
    if panel=='small':
        return model.past.previous.small.CASES
    if panel=='api':
        return model.api.study.CASES
    return ()


def masks(panel,n):
    i = np.arange(n)
    yield 'all',i>=0
    for j,name in enumerate(cases(panel)):
        yield name,i%9==j
    if panel in ('cross','stress'):
        for j,(lo,hi) in enumerate(model.api.study.SIZES):
            yield f'{int(lo)}_{int(hi)}',i//90%4==j
    if panel=='cross':
        for j,name in enumerate(model.cross.PATTERNS):
            yield name,i%3==j
    if panel=='cancel':
        yield 'aligned',i%9==4


def evaluate(ns,truth,end,point):
    v = model.past.evaluate(ns,truth,end,None,point)
    who = owners(ns)[end]
    first = np.full(len(ns),len(end),int)
    np.minimum.at(first,who,np.arange(len(end)))
    lag = np.r_[truth['lag'][end],0.][first].reshape(-1,3)[:,1:]
    v['delay'] = v['supported']*lag
    v['within6'] = v['within5']&v['by6']
    return v


def report(v,ref,mask):
    def block(x):
        return (mask[:,None]*x).reshape(10,-1).sum(1)
    def group(result):
        return (mask&result['control'][:,0]).reshape(-1,9).any(1)
    def reduce(x):
        return x.reshape(10,-1).sum(1)
    control = block(v['control'][:,:1])
    n = reduce(mask)
    row = dict(histories=int(n.sum()*2),controls=int(n.sum()),groups=int(mask.reshape(-1,9).any(1).sum()),
               control_groups=int(group(v).sum()),control=int(control.sum()))
    row['control_pct'],row['control_se'] = ratio(control,n)
    row['control_pp'],row['control_diff_se'] = ratio(control-block(ref['control'][:,:1]),n)
    row['group_pp'],row['group_diff_se'] = ratio(reduce(group(v))-reduce(group(ref)),
                                               reduce(mask.reshape(-1,9).any(1)))
    for k in ('issued','true_side','supported','by6','within5','within6','all_correct',
              'unverified','quiet','reversed'):
        z = block(v[k])
        row[k] = int(z.sum())
        if k in ('supported','within5','by6'):
            row[k+'_pct'],row[k+'_se'] = ratio(z,2*n)
            row[k+'_pp'],row[k+'_diff_se'] = ratio(z-block(ref[k]),2*n)
    for j,key in enumerate(('ahead','behind')):
        row[key] = int((mask&v['supported'][:,j]).sum())
        row[key+'_within5'] = int((mask&v['within5'][:,j]).sum())
    row['mae_m'],row['mae_se'] = ratio(block(v['error']),100.*block(v['supported']))
    row['delay_s'],row['delay_se'] = ratio(block(v['delay']),100.*block(v['supported']))
    shared = v['supported']&ref['supported']
    row['shared'] = int(block(shared).sum())
    row['gain_m'],row['gain_se'] = ratio(block((ref['error']-v['error'])*shared),100.*block(shared))
    return row


def scores(dataset,spec):
    meta,rows,_,ns = dataset
    truth = targets(meta)
    return {(mode,key):evaluate(ns,truth,end,d)
            for mode,key,end,d in model.streams(rows,ns,spec)}


def results(root,spec,panels):
    model.validate(spec)
    for panel in panels:
        ds = model.dataset(root,panel)
        records = scores(ds,spec)
        ref = records['frozen','old']
        for (mode,key),v in records.items():
            for subset,mask in masks(panel,len(ds[-1])//3):
                if subset!='all' and (mode=='direction' or key not in
                                       ('old','joint','agreement','both','persistent')):
                    continue
                yield dict(panel=panel,subset=subset,mode=mode,method=key,**report(v,ref,mask))


def contrasts(records,panel):
    if panel=='cross':
        names = cases(panel)
        pairs = [(i,j) for i in range(9) for j in range(9) if
                 (i//3==j//3 and i%3==2 and j%3!=2) or (i%3==j%3 and i//3>j//3)]
    elif panel=='stress':
        names = cases(panel)
        pairs = [(j,0) for j in range(1,9)]
    else:
        raise ValueError('no matched interventions')
    for (mode,key),v in records.items():
        for i,j in pairs:
            row = dict(panel=panel,mode=mode,method=key,case=names[i],baseline=names[j])
            for k in ('control','supported','within5','by6'):
                x = v[k][:,:1] if k=='control' else v[k]
                a,b = x[i::9],x[j::9]
                gain = (a&~b).reshape(10,-1).sum(1)
                loss = (~a&b).reshape(10,-1).sum(1)
                row[k+'_n'] = int(a.size)
                row[k+'_added'] = int(gain.sum())
                row[k+'_lost'] = int(loss.sum())
                row[k+'_pp'],row[k+'_se'] = ratio(gain-loss,np.full(10,a.size//10))
            yield row


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--panels',nargs='+',choices=PANELS,default=PANELS)
    p.add_argument('--model',type=Path,default=model.MODEL)
    p.add_argument('--train',action='store_true')
    p.add_argument('--contrasts',type=Path)
    a = p.parse_args()
    if a.train:
        model.freeze(a.root,a.model)
    spec = model.validate(json.loads(a.model.read_text()))
    save(a.out,results(a.root,spec,a.panels))
    if a.contrasts:
        save(a.contrasts,(row for panel in a.panels if panel in ('cross','stress')
                          for row in contrasts(scores(model.dataset(a.root,panel),spec),panel)))
