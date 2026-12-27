"""Compare the latest camera ray to a history-only directional floor."""
import argparse
import json
from pathlib import Path

import numpy as np

from .anchor_floor import MODEL,LEVELS,components,freeze,lower,pack,study,targets,validate
from .age_results import ratio
from .history_results import THRESHOLDS,outcomes,summarize
from .receiver_results import save


def geometry_groups(rows,ns):
    """Use matched controls only for stratification, after all decisions."""
    if len(ns)%3 or ns.sum()!=len(rows):
        raise ValueError('bad controls')
    arms = np.split(rows[:,13],np.cumsum(ns)[:-1])[::3]
    median = np.array([np.median(v[v>0.]) if np.any(v>0.) else 0. for v in arms])
    return dict(absent=median==0.,low=(median>0.) & (median<.12),
                middle=(median>=.12) & (median<.18),high=median>=.18)


def geometry(rows,ns,records,blocks):
    for band,mask in geometry_groups(rows,ns).items():
        def group(v):
            return np.where(mask,v,0).reshape(blocks,-1).sum(axis=1)
        base = group(records['dynamic','step']['supported'])
        for (_,name),r in records.items():
            count,hit = group(r['eligible']),group(r['supported'])
            pct,se = ratio(hit,count)
            diff,dse = ratio(hit-base,count)
            yield dict(band=band,method=name,triplets=int(mask.sum()),eligible=int(count.sum()),
                       supported=int(hit.sum()),supported_pct=pct,supported_se=se,
                       step_delta_pp=diff,step_delta_se=dse,
                       control=int(group(r['control']).sum()),excessive=int(group(r['excessive']).sum()))


def results(folder,spec,geometry_path=None):
    validate(spec)
    meta,rows,x,ns = study.data(folder,'test')
    labels = targets(meta)
    q = pack(rows,x,ns)
    bank = components(q,spec['weights'])
    role,start,n = study.SETS['test']
    sizes = [study.design('test',i,name)[0] for i in range(start,start+n)
             for name in study.clips(role)]
    size = np.repeat(sizes,len(study.CASES))
    for i,alpha in enumerate(LEVELS):
        limits = {k:lower(part,spec['cuts'][k][i]) for k,part in bank.items()}
        for threshold in THRESHOLDS:
            records = {}
            for key,d in limits.items():
                records['dynamic',key] = outcomes(d,ns,labels,size,threshold)
            if geometry_path and alpha==.02 and threshold==10.:
                save(geometry_path,geometry(rows,ns,records,n//12))
            yield from summarize('anchor',study.CASES,n//12,records,alpha,threshold,
                                 baseline='step',alternate='one_sided')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--freeze',type=Path)
    p.add_argument('--geometry',type=Path)
    a = p.parse_args()
    spec = freeze(a.folder,a.freeze) if a.freeze else json.loads(MODEL.read_text())
    save(a.out,results(a.folder,spec,a.geometry))
