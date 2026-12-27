"""Matched optical, timing and motion ablations for a delayed estimate of an old fix."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import bridge_review as model
from . import bridge_delay_results as prior
from .receiver_results import save

delay = model.delay
earlier = prior.earlier
mix = prior.mix
PANELS = ('uniform','tail','held','extreme')
BUDGETS = ('one_per_thousand','five_per_thousand')


def compare(root,panel,spec,base,detectors,old,ref):
    module = mix.study if panel in ('tail','uniform') else delay.study
    ds = module.data(root,panel)
    f,t = delay.previous.observations(ds,detectors)
    status = earlier.flags(f,t)
    baseline = delay.predict(f,base['fit'])
    previous = delay.previous.estimates(f,ref['weights'])
    hi = next(b for k,a,b in mix.intervals(f,previous,ref,old) if k=='envelope')
    allowed = hi< -10.
    pooled = previous[mix.replay.PRIMARY]
    subsets = list(prior.masks(panel))
    decisions,pairs,amounts,availability = [],[],[],[]
    original = baseline[0]['motion']
    cuts = base['cuts']['motion']
    for key,view in model.views(ds,f):
        new = view['count']>0
        weights = spec['fits'][key]
        results = {'original':(original,baseline[1]['motion'],baseline[1]['huber'])}
        for method in model.ABLATIONS:
            results[method] = model.predict(f,view,method,weights[method],baseline)
        # All target data below are for scoring. The estimand stays at the first fix.
        later = ds[0][view['last'],delay.study.anchor.META.index('current')]
        for subset,mask in subsets:
            used = mask[status['group']]
            active = used&new
            availability.append(dict(panel=panel,horizon_s=key,subset=subset,
                issued=int(used.sum()),updated=int(active.sum()),
                updated_control=int((active&(f['index']%3==0)).sum()),
                changed=int((active&(abs(later-t['y'])>1.)).sum()),
                added_fixes=int(view['count'][active].sum())))
        for method,(_,amount,linear) in results.items():
            for i,(name,p) in enumerate((('network',amount),('huber',linear)),1):
                for subset,mask in subsets:
                    if method not in ('original','frozen','fused') and subset!='all':
                        continue
                    stats = earlier.aggregate(f,t,status,mask,p,results['frozen'][i])
                    for reference in ('original','schedule','motion','optical'):
                        diff = earlier.aggregate(f,t,status,mask,p,results[reference][i])
                        for col in ('gain_m','gain_m_se','yield_pp','yield_diff_se'):
                            stats[reference+'_'+col] = diff[col]
                    amounts.append(dict(panel=panel,horizon_s=key,method=method,
                                        estimate=name,subset=subset,**stats))
        for budget in BUDGETS:
            initial = allowed&(original>cuts[budget])
            memories = {}
            for method,(score,_,_) in results.items():
                if method=='original':
                    call = initial
                else:
                    call = np.where(new,allowed&(score>weights[method]['cuts'][budget]),initial)
                counts = prior.outcomes(f,t,status,call,pooled)
                memories[method] = call,counts
            for method,(call,counts) in memories.items():
                for subset,mask in subsets:
                    if method not in ('original','frozen','fused') and subset!='all':
                        continue
                    keys = dict(panel=panel,horizon_s=key,method=method,
                                budget=budget,subset=subset)
                    row = prior.measure(f,t,status,call,pooled,counts,mask)
                    decisions.append(dict(**keys,**row))
                    for reference in ('original','frozen','motion','optical'):
                        if reference==method or (reference!='frozen' and method!='fused'):
                            continue
                        diff = mix.differences(counts,memories[reference][1],mask)
                        pairs.append(dict(**keys,reference=reference,**diff))
    return decisions,pairs,amounts,availability


def evaluate(root,spec):
    configs = [m.validate(json.loads(m.MODEL.read_text()))
               for m in (delay,delay.base,delay.previous)]
    detectors = delay.base.detectors()
    tables = [[],[],[],[]]
    for panel in PANELS:
        results = compare(root,panel,spec,configs[0],detectors,*configs[1:])
        for table,rows in zip(tables,results,strict=True):
            table.extend(rows)
        print(panel,[len(tab) for tab in results],flush=True)
    return tables


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('pairs',type=Path)
    p.add_argument('amounts',type=Path)
    p.add_argument('availability',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    spec = model.validate(json.loads(a.model.read_text()))
    paths = (a.out,a.pairs,a.amounts,a.availability)
    if len(set(paths))!=4 or any(path.exists() for path in paths):
        p.error('supply four fresh filenames')
    for path,rows in zip(paths,evaluate(a.root,spec),strict=True):
        save(path,rows)
