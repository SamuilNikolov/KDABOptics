"""Paired conditional errors, unconditional yields and empirical first-alert bands."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import backward_alternate as paired
from . import bridge_size as model
from .age_results import ratio
from .receiver_results import save

OTHER = ('api','cross','stress','ramp','transfer','small','dynamic','cancel')


def panels(root,transfer):
    if transfer:
        for panel in OTHER:
            yield panel,model.screen.prior.dataset(root,panel)
        yield from zip(('normal','extended'),paired.panels(root),strict=True)
    else:
        for panel in ('held','large'):
            yield panel,model.study.data(root,panel)


def subsets(panel,n):
    idx = np.arange(n)
    yield 'all',idx>=0
    if panel in ('held','large'):
        for j,key in enumerate(model.study.CASES):
            yield key,idx%9==j
        for aircraft in ('DA62','A320neo'):
            names = model.study.clips('test')
            yield aircraft,np.array([s.endswith(aircraft) for s in names])[idx//9%len(names)]
    if panel=='held':
        for j,(lo,hi) in enumerate(model.study.base.SIZES):
            yield f'{int(lo)}_{int(hi)}',idx//90%4==j


def flags(f,t):
    idx = f['index']
    group = idx//3
    controls = f['issued'][::3]
    correct = t['verified']&(t['y']< -10.)
    supported = correct&~controls[group]&(idx%3==2)
    return dict(group=group,controls=controls,correct=correct,supported=supported)


def aggregate(f,t,status,mask,point,reference):
    group,controls = status['group'],status['controls']
    idx = f['index']
    used = mask[group]
    def blocks(x):
        return x.reshape(10,-1).sum(1)
    def count(x):
        return blocks(np.bincount(group,weights=x*used,minlength=len(mask)))
    n = count(np.ones(len(idx)))
    y = t['y']
    delta = point-y
    err,base = np.abs(delta),np.abs(reference-y)
    support = status['supported']
    yield5 = support&(err<=5.)&(point< -10.)
    ref5 = support&(base<=5.)&(reference< -10.)
    out = dict(per_arm=int(mask.sum()),controls=int((mask&controls).sum()),
               issued=int(n.sum()),negative_controls=int(count(idx%3==0).sum()),
               unverified=int(count(~t['verified']).sum()),wrong=int(count(~status['correct']).sum()),
               supported=int(count(support).sum()),within5=int(count(err<=5.).sum()),
               supported5=int(count(yield5).sum()))
    for name,x in (('mae_m',err),('bias_m',delta),('gain_m',base-err)):
        out[name],out[name+'_se'] = ratio(count(x),100.*n)
    out['supported_mae_m'],out['supported_mae_se'] = ratio(count(err*support),100.*count(support))
    out['within5_pp'],out['within5_se'] = ratio(count((err<=5.).astype(int)-(base<=5.)),n)
    out['yield_pct'],out['yield_se'] = ratio(count(yield5),blocks(mask))
    out['yield_pp'],out['yield_diff_se'] = ratio(count(yield5.astype(int)-ref5),blocks(mask))
    return out


def coverage(f,t,status,point,low,high):
    if not np.isfinite([low,high]).all() or (low>high).any():
        raise ValueError('invalid interval')
    group = status['group']
    size = len(status['controls'])
    def count(x):
        return np.bincount(group,weights=x,minlength=size).reshape(10,-1).sum(1)
    n = count(np.ones(len(group)))
    covered = (low<=t['low']+1.e-7)&(high>=t['high']-1.e-7)
    call = high< -10.
    useful = call&status['supported']
    good = useful&(np.abs(point-t['y'])<=5.)&(point< -10.)
    wrong = call&~status['correct']
    cluster = group//9
    width = high-low
    out = dict(per_arm=size,issued=len(group),groups=len(np.unique(cluster)),
               groups_missed=len(np.unique(cluster[~covered])),covered=int(covered.sum()),
               resolved=int(call.sum()),wrong=int(wrong.sum()),supported=int(useful.sum()),
               supported5=int(good.sum()),narrow=int((width<=20.).sum()),
               controls=int((call&(f['index']%3==0)).sum()))
    out['coverage_pct'],out['coverage_se'] = ratio(count(covered),n)
    out['width_m'],out['width_se'] = ratio(count(width),100.*n)
    out['yield_pct'],out['yield_se'] = ratio(count(good),np.full(10,size//10))
    return out


def evaluate(ds,spec,models,panel):
    amounts,intervals = [],[]
    for policy,f in model.extract(ds,models):
        t = model.label(f,ds[0])
        status = flags(f,t)
        points,width = model.estimates(f,spec['fit'][policy])
        c = spec['calibration'][policy]
        ref = points['motion' if policy=='guard' else 'midpoint']
        for name,p in points.items():
            for subset,mask in subsets(panel,len(status['controls'])):
                amounts.append(dict(panel=panel,policy=policy,method=name,subset=subset,
                                    **aggregate(f,t,status,mask,p,ref)))
            for method,lo,hi in model.intervals(f,name,p,width,c):
                intervals.append(dict(panel=panel,policy=policy,method=name,band=method,
                                      **coverage(f,t,status,p,lo,hi)))
    return amounts,intervals


def results(root,spec,models,transfer):
    amounts,intervals = [],[]
    for panel,ds in panels(root,transfer):
        a,b = evaluate(ds,spec,models,panel)
        amounts.extend(a)
        intervals.extend(b)
    return amounts,intervals


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('intervals',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    p.add_argument('--train',action='store_true')
    p.add_argument('--transfer',action='store_true')
    a = p.parse_args()
    if a.train:
        model.freeze(a.root,a.model)
    spec = model.validate(json.loads(a.model.read_text()))
    first,bands = results(a.root,spec,model.detectors(),a.transfer)
    save(a.out,first)
    save(a.intervals,bands)
