"""Exploratory hidden-age sensitivity at first response, excluding confirmation draws."""
import argparse
import csv
from pathlib import Path

import numpy as np

from . import coherence as model
from . import coherence_report as report
from . import coherence_run as run

AGES = (0.,.25,.50,.65,.80,1.,1.30,1.50)


def margin(estimate,speed,sigma,age,scale):
    """Metres beyond a timing and noise allowance, clipped at zero."""
    if not np.isfinite([age,scale]).all() or min(age,scale)<0:
        raise ValueError('invalid allowances')
    if not all(np.isfinite(x).all() for x in (estimate,speed,sigma)):
        raise ValueError('invalid observation')
    if np.any(speed<0) or np.any(sigma<0):
        raise ValueError('negative uncertainty or speed')
    return np.maximum(0.,np.abs(estimate)-speed*age-scale*sigma)


def trial(data,sizes):
    active = model.field(data,'active')>0
    x = model.inputs(data)
    results = {}
    for age in AGES:
        for scale in (0.,1.96):
            excess = margin(x['raw'],x['speed'],x['sigma'],age,scale)
            release = active&(excess>0)
            score = model.evaluate(data,release,sizes)
            for size in (0,*run.base.SIZES):
                subset = sizes==size if size else np.ones_like(sizes,bool)
                if not subset.any():
                    continue
                # A matched control and both shift directions share one denominator.
                count = np.column_stack([score['false'][subset].sum(axis=0),
                                         score['paired'][subset].sum(axis=0),
                                         score['within5'][subset].sum(axis=0)])
                results[age,scale,size] = (int(subset.sum()),count)
    return results


def summarize(blocks):
    if not blocks:
        raise ValueError('missing timing blocks')
    for key in blocks[0]:
        age,scale,size = key
        n = blocks[0][key][0]
        if any(b[key][0]!=n for b in blocks):
            raise ValueError('unbalanced exposure')
        total = np.stack([b[key][1] for b in blocks])
        baseline = np.stack([b[0.,0.,size][1] for b in blocks])
        diff = (total-baseline)*100/n
        se = diff.std(axis=0,ddof=1)/np.sqrt(len(blocks)) if len(blocks)>1 else None
        for i,case in enumerate(run.CASES):
            row = dict(case=case,age_s=age,sigma_factor=scale,shift_m=size or 'all',
                       blocks=len(blocks),total=n*len(blocks))
            for j,name in enumerate(('false','forward','backward','forward5','backward5')):
                row[name] = int(total[:,i,j].sum())
                row[name+'_delta_pp'] = round(diff[:,i,j].mean(),4)
                row[name+'_paired_se_pp'] = '' if se is None else round(se[i,j],4)
            yield row


def sweep(folder,end):
    if not run.CAL_END<end<=run.BLIND_START or (end-run.CAL_END)%report.BLOCK:
        raise ValueError('only complete exploration blocks allowed')
    run.verify(folder)
    blocks = []
    for i in range(run.CAL_END,end,report.BLOCK):
        batch = report.load(folder,i,i+report.BLOCK)
        sizes = np.repeat([run.schedule(k)[1] for k in range(i,i+report.BLOCK)],batch.shape[1])
        data = batch.reshape(-1,*batch.shape[2:])[:,:,:,0,:]
        blocks.append(trial(data,sizes))
    return list(summarize(blocks))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--end',type=int,required=True)
    args = p.parse_args()
    rows = sweep(args.folder,args.end)
    with args.output.open('x',newline='',encoding='utf8') as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
