"""Paired gains on complete balanced blocks. SE only represents Monte Carlo error."""
import argparse
import csv
from pathlib import Path

import numpy as np

from .witness_run import read,BLOCK,RULES,METHODS,COUNTS


def block_rows(records,rule='joint'):
    idx = RULES.index(rule)
    scores = {}
    for row,data in records:
        k = row['index']%BLOCK
        if k==0:
            scores = {}
        # Per-method rates over clips, then over amplitudes and directions.
        x = data[:,:,:,idx,:].mean(axis=0)
        p = row['quality']
        def add(group,sample):
            key = (p,group)
            if key not in scores:
                scores[key] = []
            scores[key].append(sample)
        add('all',x.mean(axis=1))
        add('ahead',x[:,::2,:].mean(axis=1))
        add('behind',x[:,1::2,:].mean(axis=1))
        add(f"offset_{row['offset']:+.0f}",x.mean(axis=1))
        for i,size in enumerate(row['sizes']):
            add(f'size_{size}',x[:,2*i:2*i+2,:].mean(axis=1))
        if k==BLOCK-1:
            yield {key:np.mean(v,axis=0) for key,v in scores.items()}


def estimates(records,rule='joint'):
    blocks = list(block_rows(records,rule))
    if not blocks:
        raise ValueError('requires a complete block')
    for key in sorted(blocks[0]):
        values = 100.*np.array([b[key] for b in blocks])
        base = values[:,METHODS.index('original'),:]
        for j,m in enumerate(METHODS):
            delta = values[:,j,:]-base
            stats = dict(condition=key[0],subset=key[1],clock=m,rule=rule,blocks=len(blocks))
            for k in ('false','signed','within5'):
                i = COUNTS.index(k)
                stats[k+'_pct'] = round(float(values[:,j,i].mean()),5)
                stats[k+'_delta_pp'] = round(float(delta[:,i].mean()),5)
                stats[k+'_mcse_pp'] = (round(float(delta[:,i].std(ddof=1)/np.sqrt(len(blocks))),5)
                                      if len(blocks)>1 else '')
            yield stats


def generate(folder,limit,dest,rule='joint'):
    if limit<1 or limit%BLOCK:
        raise ValueError(f'request multiples of {BLOCK} batches')
    results = list(estimates(read(folder,limit),rule))
    with dest.open('x',encoding='utf8',newline='') as f:
        w = csv.DictWriter(f,fieldnames=list(results[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(results)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('dest',type=Path)
    p.add_argument('--limit',type=int,required=True)
    p.add_argument('--rule',choices=RULES,default='joint')
    args = p.parse_args()
    generate(args.folder,args.limit,args.dest,args.rule)
