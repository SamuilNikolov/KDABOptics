"""Sensitivity to instrumentation at 1 Hz using distinct first decisions on each arm."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_epoch as model
from .age_results import ratio
from .receiver_results import save

BUDGET = model.BUDGETS[0]
REFERENCE = 'agreement'


def masks(split='test'):
    role,start,n = model.study.SETS[split]
    names = model.study.base.clips(role)
    i = np.arange(n*len(names)*9)
    yield 'all',i>=0
    extra = np.repeat([model.study.design(split,j,name)[2]
                       for j in range(start,start+n) for name in names],9)
    for a,b in model.previous.study.AGES:
        yield f'age_{a}_{b}',(extra>=a)&(extra<b)
    for j,case in enumerate(model.study.CASES):
        yield case,i%9==j
    for j,(a,b) in enumerate(model.study.BINS):
        yield f'{int(a)}_{int(b)}',i//(len(names)*9)%4==j
    for kind in ('DA62','A320neo'):
        yield kind,np.array([s.endswith(kind) for s in names])[i//9%len(names)]


def first(n,index,screen,labels,y,method,cut,release):
    valid,z,p = screen
    use = valid&(np.abs(z)>cut)
    chosen = np.full(n,len(z),int)
    j = np.flatnonzero(use)
    np.minimum.at(chosen,index[j],j)
    issued = chosen<len(z)
    i = np.where(issued,chosen,0)
    verified = issued&labels[i]
    if method!='ray':
        verified &= labels[np.maximum(i-1,0)]
    def take(a):
        return np.where(issued,a[i],0.)
    return dict(eligible=np.bincount(index,weights=valid,minlength=n)>0.,
                issued=issued,verified=verified,point=take(p),truth=take(y),time=take(release))


def outcomes(arms):
    control = arms[0]['issued']
    out = dict(control=control)
    for sign,name,arm in zip(model.SIGNS[1:],model.ARM[1:],arms[1:],strict=True):
        issued,verified,y,p = (arm[k] for k in ('issued','verified','truth','point'))
        correct = verified&(sign*y>10.)&(sign*p>10.)
        support = correct&~control
        err = abs(p-y)
        out[name] = dict(eligible=arm['eligible'],issued=issued,unverified=issued&~verified,
                         early=issued&(y==0.),correct=correct,wrong=issued&~correct,
                         supported=support,precise=support&(err<=5.),err=err,time=arm['time'])
    return out


def summarize(out,mask):
    def blocks(v):
        return (v*mask).reshape(10,-1).sum(1)
    total = blocks(mask)
    def counts(key,v):
        a = blocks(v)
        row[key] = int(a.sum())
        row[key+'_pct'],row[key+'_se'] = ratio(a,total)
    row = dict(n=int(mask.sum()))
    counts('control',out['control'])
    for side in model.ARM[1:]:
        x = out[side]
        for k in ('eligible','issued','wrong','unverified','early','correct','supported','precise'):
            counts(side+'_'+k,x[k])
        for k,field in (('mae_m','err'),('release_s','time')):
            row[side+'_'+k],row[side+'_'+k+'_se'] = ratio(
                blocks(x['supported']*x[field]),100.*blocks(x['supported']))
    return row


def changes(out,baseline):
    def values(o):
        return dict(control=o['control'],forward=o['forward']['supported'],
                    backward=o['backward']['supported'],
                    forward5=o['forward']['precise'],backward5=o['backward']['precise'])
    from .bridge_mix_results import differences
    return differences(values(out),values(baseline),np.ones(len(out['control']),bool))


def predictions(ds,spec,source,fixed):
    _,ns,_,r = ds
    profile = 'ms50' if fixed else source
    assumed = model.measurement(r[:0],'ms50')[1] if fixed else None
    results = {}
    for idx,_,screens,labels,y in model.batch(ds,source,assumed=assumed):
        for method,screen in screens.items():
            for budget,cut in spec['cuts'][profile][method].items():
                arm = first(len(ns),idx,screen,labels,y,method,cut,r[:,0])
                results.setdefault((method,budget),[]).append(arm)
    return {k:outcomes(v) for k,v in results.items()}


def evaluate(root,spec):
    ds = model.study.data(root,'test')
    groups = list(masks())
    baseline = predictions(ds,spec,'ms50',False)
    tables,pairs = [],[]
    for source in model.SOURCES:
        for fixed in (False,True):
            values = baseline if source=='ms50' else predictions(ds,spec,source,fixed)
            for (method,budget),out in values.items():
                keys = dict(clock=source,calibration='fixed50' if fixed else 'matched',
                            method=method,budget=budget)
                for subset,mask in groups:
                    if subset!='all' and (budget!=BUDGET or fixed or method not in ('ray','motion',REFERENCE)):
                        continue
                    tables.append(dict(**keys,subset=subset,**summarize(out,mask)))
                for label,ref in (('ms50',baseline[method,budget]),('agreement',values[REFERENCE,budget])):
                    pairs.append(dict(**keys,reference=label,**changes(out,ref)))
        print(source,len(tables),flush=True)
    return tables,pairs


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('paired',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    if a.out==a.paired or a.out.exists() or a.paired.exists():
        p.error('use fresh paths')
    spec = model.validate(json.loads(a.model.read_text()))
    for path,rows in zip((a.out,a.paired),evaluate(a.root,spec),strict=True):
        save(path,rows)
