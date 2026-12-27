"""Check optical linkage after a simulated shift before any alert decision."""
import argparse
from pathlib import Path

import numpy as np

from . import aid_range_trials as study
from .age_results import ratio
from .aid_floor import take,targets
from .anchor_floor import projection
from .receiver_results import save
from .split_scan_model import owners


def link_counts(meta,rows,ns):
    if len(ns)%3 or ns.sum()!=len(rows) or len(meta)!=len(rows):
        raise ValueError('incomplete comparison')
    truth = targets(meta)
    active = projection(rows)[-1]
    idx = owners(ns)
    after = (truth['current']!=0.)&(rows[:,0]>0.)
    confirmed = after&truth['verified']
    def count(flag):
        return np.bincount(idx[flag],minlength=len(ns)).reshape(-1,3)[:,1:]
    all_rows = count(after)
    good = count(confirmed)
    usable = count(confirmed&active)
    return dict(any_link=all_rows>0,verified=good>0,any_uncertain=all_rows>good,
                usable=usable>0,three_usable=usable>=3)


def results(folder):
    test = study.data(folder,'test')
    samples = {}
    for i,case in enumerate(study.CASES):
        meta,rows,_,ns = take(test,np.arange(len(test[-1])//3)%len(study.CASES)==i)
        samples[case] = link_counts(meta,rows,ns)
    def blocks(v):
        return v.reshape(10,-1).sum(1)
    for (mode,band),stats in samples.items():
        for title,ix in (('both',slice(None)),('ahead',0),('behind',1)):
            for name,values in stats.items():
                data = blocks(values[:,ix])
                ref = blocks(samples[mode,'small'][name][:,ix])
                denom = blocks(np.ones_like(values[:,ix]))
                pct,se = ratio(data,denom)
                diff,dse = ratio(data-ref,denom)
                yield dict(mode=mode,band=band,direction=title,metric=name,
                           histories=int(denom.sum()),count=int(data.sum()),pct=pct,se=se,
                           change_small_pp=diff,change_small_se=dse)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,results(a.folder))
