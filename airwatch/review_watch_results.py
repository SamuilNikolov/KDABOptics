"""First passage, distinct support, clock transfer and cumulative control risk."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import review_watch as model
from . import bridge_delay_results as metrics
from .age_results import ratio
from .receiver_results import save

PANELS = ('uniform','tail','held','extreme','together','separate')
paired = model.controls.paired


def load(root,panel):
    if panel in paired.SETS:
        return paired.data(root,panel)
    if panel in ('uniform','tail'):
        return model.mix.study.data(root,panel)
    return model.delay.study.data(root,panel)


def masks(panel):
    if panel not in paired.SETS:
        yield 'all',np.ones(10800,bool)
        return
    role,start,n = paired.SETS[panel]
    age = np.repeat([paired.design(panel,i,name)[2] for i in range(start,start+n)
                     for name in paired.clips(role)],9)
    idx = np.arange(len(age))
    yield 'all',idx>=0
    for j,k in enumerate(paired.CASES):
        yield k,idx%9==j
    for j,(a,b) in enumerate(paired.broad.BINS):
        yield f'{int(a)}_{int(b)}',idx//90%4==j
    for a,b in model.delay.study.AGES:
        yield f'age_{a}_{b}',(age>=a)&(age<b)


def timing(first,s,mask):
    """Deadlines measured from first backward comparison release, not hidden onset."""
    use = (first>=0)&mask[s['group']]
    support = use&s['supported']
    def blocks(x):
        return np.bincount(s['group'],weights=x,minlength=len(mask)).reshape(10,-1).sum(1)
    elapsed = np.array(model.STAGES)[first]
    summary = {}
    for k,a in enumerate(('now','early','middle','late')):
        summary['resolved_'+a] = int((use&(first==k)).sum())
        summary['supported_'+a] = int((support&(first==k)).sum())
    summary['wait_s'],summary['wait_se'] = ratio(blocks(elapsed*support),100.*blocks(support))
    return summary


def panel_results(ds,panel,configs,spec):
    f,p,rules = model.candidates(ds,configs)
    truth = model.delay.base.label(f,ds[0])
    status = metrics.earlier.flags(f,truth)
    observations = {}
    for m,b,k,x in rules:
        for cal in model.CALIBRATIONS:
            c = model.threshold(spec,m,b,k,cal)
            first = model.decide(x,c)
            counts = metrics.outcomes(f,truth,status,first>=0,p)
            observations[m,b,k,cal] = first,counts
    tables,pairs,matched = [],[],{}
    subsets = list(masks(panel))
    for (m,b,k,cal),(first,counts) in observations.items():
        for subset,mask in subsets:
            if (subset!='all' and (m not in ('fused','optical') or b!=model.BUDGETS[0]
                    or k not in ('initial','any','distinct','consecutive'))):
                continue
            keys = dict(panel=panel,method=m,budget=b,rule=k,calibration=cal,subset=subset)
            row = metrics.measure(f,truth,status,first>=0,p,counts,mask)
            timing_stats = timing(first,status,mask)
            tables.append(dict(**keys,**row,**timing_stats))
            if subset=='all':
                refs = [('initial','original')]
                if k=='distinct':
                    refs.append(('twice',cal))
                if k=='fresh':
                    refs.append(('any',cal))
                if cal!='original' and k!='initial':
                    refs.append((k,'original'))
                for rk,rc in refs:
                    if (rk,rc)==(k,cal):
                        continue
                    before = observations[m,b,rk,rc][1]
                    changes = model.mix.differences(counts,before,mask)
                    pairs.append(dict(**keys,reference=rk,reference_calibration=rc,**changes))
            if panel in paired.SETS:
                matched[m,b,k,cal,subset] = counts
    return tables,pairs,matched


def clock_pairs(a,b):
    subsets = dict(masks('together'))
    for (m,budget,k,c,sub),counts in a.items():
        other = b[m,budget,k,c,sub]
        mask = subsets[sub]
        change = model.mix.differences(counts,other,mask)
        if sub=='normal' and any(change[key+'_added'] or change[key+'_lost'] for key in counts):
            raise ValueError('identical clock case changed')
        yield dict(method=m,budget=budget,rule=k,calibration=c,subset=sub,**change)


def evaluate(root,spec):
    configs = model.models()
    tables,pairs,paired_sets = [],[],{}
    for panel in PANELS:
        data = load(root,panel)
        a,b,matched = panel_results(data,panel,configs,spec)
        del data
        tables.extend(a)
        pairs.extend(b)
        if panel in paired.SETS:
            paired_sets[panel] = matched
        print(panel,len(a),len(b),flush=True)
    return tables,pairs,list(clock_pairs(paired_sets['separate'],paired_sets['together']))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('pairs',type=Path)
    p.add_argument('clocks',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    spec = model.validate(json.loads(a.model.read_text()))
    paths = (a.out,a.pairs,a.clocks)
    if len(set(paths))!=3 or any(p.exists() for p in paths):
        p.error('use three fresh output paths')
    for path,rows in zip(paths,evaluate(a.root,spec),strict=True):
        save(path,rows)
