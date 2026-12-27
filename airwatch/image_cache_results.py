"""Compare cache interventions with fixed paired controls and original or stress cutoffs."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_cache as model
from . import image_epoch_results as report
from . import image_geometry_results as geometry
from . import image_geometry_trials as repeat
from .receiver_results import save


def predictions(ds,spec,*,observe=model.observations):
    arms = {}
    for idx,ok,scores,labels,y in observe(ds,spec['weights']):
        for key,pair in scores.items():
            for policy,cut in spec['cuts'][key].items():
                screen = model.base.select(ok,*pair,cut)
                chosen = report.first(len(ds[1]),idx,screen,labels,y,key,0.,ds[3][:,0])
                arms.setdefault((key,policy),[]).append(chosen)
    return {k:report.outcomes(v) for k,v in arms.items()}


def first_displaced(ds):
    _,ns,_,r = ds
    out = np.full(len(ns),np.inf)
    used = r[:,15]>10.
    np.minimum.at(out,np.repeat(np.arange(len(ns)),ns)[used],r[used,0])
    return out


def summarize(out,mask,onset):
    row = report.summarize(out,mask)
    row['observed'] = int(np.sum(mask&np.isfinite(onset)))
    row['groups'] = int(mask.reshape(-1,9).any(1).sum())
    row['groups_hit'] = int((mask&out['control']).reshape(-1,9).any(1).sum())
    for side in geometry.SIDES:
        x = out[side]
        good = mask&x['supported']
        dt = x['time'][good]-onset[good]
        if not np.isfinite(dt).all() or (dt<0.).any():
            raise ValueError('early supported crossing')
        row[side+'_within2s'] = int((dt<=2.).sum())
        row[side+'_delay_s'] = round(float(dt.mean()),4) if len(dt) else ''
    return row


def evaluate(root,spec):
    with repeat.registered(repeat.CACHE) as split:
        groups = list(report.masks(split))
    ds = repeat.data(root,name=repeat.CACHE)
    rows,pairs = [],[]
    cumulative = {}
    for case in model.CASES:
        sample = model.variant(ds,case,'test')
        onset = first_displaced(sample)
        values = predictions(sample,spec)
        for (method,policy),out in values.items():
            keys = dict(cache=case,method=method,policy=policy)
            for group,mask in groups:
                if group not in ('all','DA62','A320neo') and (
                        case not in ('original','pair','deep') or
                        method not in ('history','broad','auxiliary','consensus') or
                        policy=='one'):
                    continue
                rows.append(dict(**keys,subset=group,**summarize(out,mask,onset)))
            for ref,target in [('baseline',('history','original')),
                               ('matched',('history',policy)),('self',(method,'original'))]:
                pairs.append(dict(**keys,reference=ref,**geometry.paired(out,values[target])))
            cumulative.setdefault((method,policy),[]).append(out['control'])
        print(case,len(sample[3]),len(rows),flush=True)
    union = []
    for (method,policy),cases in cumulative.items():
        for label,n in [('one',len(model.NARROW)),('several',len(model.BROAD)),('all',len(model.CASES))]:
            matrix = np.array(cases[:n])
            any_hit = matrix.any(0)
            blocks = any_hit.reshape(10,-1)
            rate,se = report.ratio(blocks.sum(1),np.full(10,blocks.shape[1]))
            union.append(dict(method=method,policy=policy,span=label,variants=n,
                              histories=any_hit.size,total_hits=int(matrix.sum()),
                              affected=int(any_hit.sum()),affected_pct=rate,affected_se=se,
                              groups=any_hit.size//9,groups_hit=int(any_hit.reshape(-1,9).any(1).sum())))
    return rows,pairs,union


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('pairs',type=Path)
    p.add_argument('union',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    paths = [a.out,a.pairs,a.union]
    if len(set(paths))!=3 or any(path.exists() for path in paths):
        p.error('use fresh paths')
    spec = model.validate(json.loads(a.model.read_text()))
    for path,rows in zip(paths,evaluate(a.root,spec),strict=True):
        save(path,rows)
