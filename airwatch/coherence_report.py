"""Evaluate frozen screens on complete, paired 18-batch timing blocks."""
import argparse
import csv
from pathlib import Path

import numpy as np

from . import coherence_run as run
from . import coherence as model

BLOCK = run.base.BLOCK
PROFILES = len(run.base.CASES)


def load(folder,start,end):
    return np.stack([run.load_one(folder/f'{i:06d}.npz',i) for i in range(start,end)])


def pool(batch,horizon):
    return batch[:,:,:PROFILES,:,horizon,:].reshape(-1,PROFILES,3,len(run.FIELDS))


def calibrate(folder):
    fit = load(folder,0,run.FIT_END)
    cal = load(folder,run.FIT_END,run.CAL_END)
    return [model.train(pool(fit,h),pool(cal,h)) for h in (0,1)]


def block(batch,start,models):
    sizes = np.repeat([run.schedule(i)[1] for i in range(start,start+len(batch))],batch.shape[1])
    rows = batch.reshape(-1,*batch.shape[2:])
    out = {}
    for h,trained in enumerate(models):
        data = rows[:,:,:,h,:]
        for name,released in model.screens(data,trained):
            result = model.evaluate(data,released,sizes)
            for metric,values in result.items():
                out[h,name,metric] = values.sum(axis=0)
    return out


def summarize(blocks,models):
    if not blocks:
        raise ValueError('no complete blocks')
    n = len(run.base.VIEWS)*BLOCK
    for h,name,metric in blocks[0]:
        data = np.stack([b[h,name,metric] for b in blocks])
        base = np.stack([b[h,'original',metric] for b in blocks])
        threshold = models[h][name][1] if name in models[h] else ''
        for i,case in enumerate(run.CASES):
            for j,sign in enumerate(['control'] if metric=='false' else ['forward','backward']):
                counts = data[:,i] if metric=='false' else data[:,i,j]
                original = base[:,i] if metric=='false' else base[:,i,j]
                change = (counts-original)*100./n
                yield dict(horizon_s=3.5*h,method=name,case=case,metric=metric,arm=sign,
                           count=int(counts.sum()),total=n*len(blocks),blocks=len(blocks),
                           percent=round(counts.mean()*100/n,4),delta_pp=round(change.mean(),4),
                           paired_se_pp=round(change.std(ddof=1)/np.sqrt(len(blocks)),4)
                           if len(blocks)>1 else '',cut=threshold)


def report(folder,end,blind=False):
    run.verify(folder)
    start = run.BLIND_START if blind else run.CAL_END
    if end<=start or (end-start)%BLOCK or not blind and end>run.BLIND_START:
        raise ValueError('require whole blocks inside the chosen split')
    models = calibrate(folder)
    blocks = [block(load(folder,i,i+BLOCK),i,models) for i in range(start,end,BLOCK)]
    return list(summarize(blocks,models))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--end',type=int,required=True,help='exclusive batch index')
    p.add_argument('--blind',action='store_true')
    a = p.parse_args()
    result = report(a.folder,a.end,a.blind)
    with a.output.open('x',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(result[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(result)
