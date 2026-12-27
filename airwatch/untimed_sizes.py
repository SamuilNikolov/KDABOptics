"""Separate distance sensitivity from magnitude error on common supported histories."""
import argparse
import json
from pathlib import Path

import numpy as np

from .age_results import ratio
from .aid_distance import errors
from .receiver_results import save
from .untimed_floor import MODEL,limits,study,summarize,targets,validate


def summarize_sizes(bank,size):
    def blocks(z):
        return z.reshape(10,-1).sum(1)
    masks = dict(all=size>0.,small=size<25.,middle=(size>=25.)&(size<65.),large=size>=65.)
    base,base_error = bank['step']
    for band,select in masks.items():
        mask = select[:,None]
        denom = blocks(mask)*2
        for method,(ok,err) in bank.items():
            both = ok&base&mask
            keep = ok&mask
            precise = keep&(err<=5.)
            counts = blocks(keep)
            pct,se = ratio(counts,denom)
            gain,gse = ratio(counts-blocks(base&mask),denom)
            improvement,ise = ratio(blocks(both*(base_error-err)),100.*blocks(both))
            yield dict(method=method,band=band,opportunities=int(denom.sum()),
                       supported=int(keep.sum()),ahead=int(keep[:,0].sum()),
                       behind=int(keep[:,1].sum()),within5=int(precise.sum()),
                       support_pct=pct,se=se,gain_step_pp=gain,gain_step_se=gse,
                       common=int(both.sum()),common_reduction_m=improvement,common_se=ise)


def results(folder):
    spec = validate(json.loads(MODEL.read_text()))
    meta,rows,x,ns = study.data(folder,'test')
    q = summarize(rows,x,ns)
    labels = targets(meta)
    role,first,n = study.SETS['test']
    size = np.repeat([study.design('test',i,name)[0] for i in range(first,first+n)
                      for name in study.clips(role)],len(study.CASES))
    bank = {}
    for key,d,part in limits(q,spec,0):
        ok,stats = errors(d,ns,labels,dict(original=part[0]))
        bank[key] = ok,stats['original'][0]
    yield from summarize_sizes(bank,size)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,results(a.folder))
