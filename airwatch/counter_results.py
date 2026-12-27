"""Independent sample counters, clock resets, correlated resets and receipt proxies."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import relative_clock as relative

from . import counter_clock as model
from . import counter_trials as study
from . import relative_results as prior
from .age_results import ratio
from .anchor_floor import targets
from .receiver_results import save

CASES = dict(clean=('standard','full'),missing=('standard','loss'),
             jitter=('coarse','full'),minor=('jump','full'),major=('slip','full'),
             other=('standard','slip'),independent=('slip','slip'),
             synced=('aligned','full'),common=('aligned','aligned'),
             proxy=('standard','pulse'),both_proxy=('pulse','pulse'))


def report(stats,base,part):
    def select(item,key):
        return item[key][:,part,:]
    signs = stats['issued'].shape[-1]
    def blocks(v):
        return v.reshape(10,-1).sum(1)
    n = blocks(np.ones_like(select(stats,'issued')))
    row = dict(histories=int(n.sum()),control_histories=int(n.sum()//signs))
    for k in ('issued','control','correct','supported','within5','by6','quiet','opposite'):
        values = select(stats,k)
        a,b = blocks(values),blocks(select(base,k))
        row[k] = int(a.sum()//signs if k=='control' else a.sum())
        if k in ('supported','control','within5'):
            row[k+'_pct'],row[k+'_se'] = ratio(a,n)
            row[k+'_vs_primary_pp'],row[k+'_vs_primary_se'] = ratio(a-b,n)
    ok = select(stats,'supported')
    error = select(stats,'abs_error')
    both = ok&select(base,'supported')
    row['mae_m'],row['mae_se'] = ratio(blocks(error),100.*blocks(ok))
    row['shared'] = int(both.sum())
    row['shared_gain_m'],row['shared_gain_se'] = ratio(
        blocks((select(base,'abs_error')-error)*both),100.*blocks(both))
    return row


def results(root,spec):
    relative.validate(spec)
    cut = spec['cuts']['nominal']['learn']
    for panel in study.PANELS:
        meta,rows,ns,primary = study.source.read(root,panel,'test')
        secondary = study.read(root,panel)
        truth = targets(meta)
        for case,(left,right) in CASES.items():
            a,b = primary[:,study.source.CLOCKS.index(left)],secondary[:,study.FIELDS.index(right)]
            values = {k:prior.first(ns,truth,end,z,d,cut)
                      for k,end,z,d in model.paired(rows,ns,a,b,spec)}
            for key,result in values.items():
                for subset,part in prior.selections(panel,False):
                    yield dict(panel=panel,subset=subset,case=case,method=key,
                               **report(result,values['primary'],part))
            if panel=='cancel':
                for key,result in values.items():
                    for j,sign in enumerate(('ahead','behind')):
                        yield dict(panel=panel,subset='aligned_'+sign,case=case,method=key,
                                   **direction(result,values['primary'],j))


def direction(stats,base,j):
    # A single sign keeps the original matched control exactly once.
    counts = {}
    for meta,key in ((stats,'v'),(base,'ref')):
        counts[key] = {k:v[:,:,j:j+1] for k,v in meta.items()}
    return report(counts['v'],counts['ref'],4)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,results(a.root,json.loads(relative.MODEL.read_text())))
