"""Separate timing sensitivity from performance on the original first candidate."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import clock_transfer as model
from . import review_watch_results as previous
from .age_results import ratio
from .receiver_results import save

PANELS = (*previous.PANELS,'partial','switch')
MATCH = {'separate':'together','switch':'partial'}
metrics = previous.metrics


def masks(panel):
    if panel not in ('partial','switch'):
        yield from previous.masks(panel)
        return
    role,start,n = model.study.SETS[panel]
    age = np.repeat([model.study.design(panel,i,name)[2] for i in range(start,start+n)
                     for name in model.study.clips(role)],9)
    idx = np.arange(len(age))
    yield 'all',idx>=0
    for j,k in enumerate(model.study.CASES):
        yield k,idx%9==j
    for j,(a,b) in enumerate(model.study.broad.BINS):
        yield f'{int(a)}_{int(b)}',idx//90%4==j
    for a,b in model.delay.study.AGES:
        yield f'age_{a}_{b}',(age>=a)&(age<b)


def threshold(spec,name,budget,calibration):
    cuts = spec['cuts'][name]
    if calibration=='worst':
        return max(c[budget] for c in cuts.values())
    if calibration!='nominal':
        raise ValueError('unknown timing calibration')
    return cuts['nominal'][budget]


def matched(a,b,panel):
    """Restrict point stability to common epochs. Compare calls over the full population."""
    u,v = a['samples'],b['samples']
    i,j = model.pairs(u,v)
    if not len(i):
        raise ValueError('no aligned comparisons')
    block = u['index'][i]//(12*10*27)
    n = np.bincount(block,minlength=10)
    def mean(x):
        return ratio(np.bincount(block,weights=x,minlength=10),100.*n)
    gaps = {}
    for name in model.METHODS:
        gaps[name] = np.abs(a['points'][name][i]-b['points'][name][j])
    for (name,budget,cal),counts in b['decisions'].items():
        ref = a['decisions'][name,budget,cal]
        changes = model.watch.mix.differences(counts,ref,np.ones(10800,bool))
        normal = np.arange(10800)%9==0
        if any((counts[k][normal]!=ref[k][normal]).any() for k in counts):
            raise ValueError('normal-case pairing mismatch')
        out = dict(panel=panel,reference=MATCH[panel],method=name,budget=budget,
                   calibration=cal,aligned=len(i),**changes)
        for key,values in (('difference_m',gaps[name]),
                           ('gain_m',gaps['pooled']-gaps[name]),
                           ('signed_m',b['points'][name][j]-a['points'][name][i]),
                           ('first_mae',np.abs(a['points'][name][i]-u['y'][i])),
                           ('second_mae',np.abs(b['points'][name][j]-v['y'][j]))):
            out[key],out[key+'_se'] = mean(values)
        yield out


def evaluate(root,spec):
    _,baseline,prior,old,detectors = model.watch.models()
    decisions,amounts,comparisons,clocks = [],[],[],[]
    history = {}
    for panel in PANELS:
        ds = (model.study.data(root,panel) if panel in ('partial','switch')
              else previous.load(root,panel))
        f,t = model.delay.previous.observations(ds,detectors)
        status = metrics.earlier.flags(f,t)
        ok = model.span(f,prior,old)
        views = list(masks(panel))
        scores,points = {},{}
        for name,score,point in model.alternatives(f,spec['weights'],baseline):
            scores[name],points[name] = score,point
        signals = {}
        for name,point in points.items():
            for subset,mask in views:
                stats = metrics.earlier.aggregate(f,t,status,mask,point,points['pooled'])
                other = metrics.earlier.aggregate(f,t,status,mask,point,points['original'])
                for key in ('gain_m','gain_m_se','yield_pp','yield_diff_se'):
                    stats['original_'+key] = other[key]
                amounts.append(dict(panel=panel,method=name,subset=subset,**stats))
            for budget in model.BUDGETS:
                for cal in ('nominal','worst'):
                    limit = threshold(spec,name,budget,cal)
                    call = ok&(scores[name]>limit)&(point< -10.)
                    signals[name,budget,cal] = metrics.outcomes(f,t,status,call,point)
        for (name,budget,cal),counts in signals.items():
            point = points[name]
            passed = ok&(scores[name]>threshold(spec,name,budget,cal))
            call = passed&(point< -10.)
            for subset,mask in views:
                if subset!='all' and (budget!=model.BUDGETS[0] or cal!='nominal'):
                    continue
                info = dict(panel=panel,method=name,budget=budget,calibration=cal,subset=subset)
                row = metrics.measure(f,t,status,call,point,counts,mask)
                mismatch = (passed&(point>=-10.)&mask[status['group']]).sum()
                decisions.append(dict(**info,**row,point_conflict=int(mismatch)))
                if subset=='all':
                    for ref in ('pooled','original'):
                        if ref==name:
                            continue
                        changes = model.watch.mix.differences(counts,signals[ref,budget,cal],mask)
                        comparisons.append(dict(**info,reference=ref,**changes))
        if panel in MATCH or panel in MATCH.values():
            row = ds[1][f['end']]
            samples = dict(index=f['index'],signature=row[:,[2,3,4,5,9]],
                           y=t['y'],verified=t['verified'])
            pack = dict(samples=samples,points=points,decisions=signals)
            if panel in MATCH:
                clocks.extend(matched(history.pop(MATCH[panel]),pack,panel))
            else:
                history[panel] = pack
        del ds
        print(panel,len(t['y']),flush=True)
    return decisions,amounts,comparisons,clocks


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('amounts',type=Path)
    p.add_argument('pairs',type=Path)
    p.add_argument('clocks',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    spec = model.validate(json.loads(a.model.read_text()))
    paths = (a.out,a.amounts,a.pairs,a.clocks)
    if len(set(paths))!=4 or any(path.exists() for path in paths):
        p.error('use fresh paths')
    for path,rows in zip(paths,evaluate(a.root,spec),strict=True):
        save(path,rows)
