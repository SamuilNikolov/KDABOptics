"""Compare first and repeated screening at separately calibrated control budgets."""
import argparse
import csv
from pathlib import Path

import numpy as np

from . import motion_pool as pool
from .coherence import cutoff


def field(rows,key):
    return rows[...,1+pool.FIELDS.index(key)]


def compatible(rows,gate,mode):
    if gate not in pool.GATES or mode not in ('first','repeat'):
        raise ValueError('unknown gate or policy')
    active = (field(rows,'active')>0)&(rows[...,0]<=pool.GATES.index(gate))
    if mode=='first':
        active &= active.cumsum(axis=-1)==1
    return active


def scores(rows):
    return np.abs(field(rows,'raw').astype(float))/np.maximum(8.,field(rows,'speed'))


def fit(controls,gate,mode):
    # Maximum over an episode controls the chance of any release, including
    # repeated looks. This maximum is never used to time a response.
    mask = compatible(controls,gate,mode)
    values = np.where(mask,scores(controls),0.).max(axis=-1)
    active = mask.any(axis=-1)
    cut = cutoff(values,active)
    released = ((values>cut)&active).sum(axis=0)
    if released.max()>len(values)//100:
        raise ValueError('inconsistent threshold')
    return cut,int(released.max())


def decide(rows,gate,mode,cut):
    eligible = compatible(rows,gate,mode)
    release = eligible & (scores(rows)>cut)
    # Return only the earliest passing update, never the largest future step.
    first = release.argmax(axis=-1)
    chosen = np.take_along_axis(rows,first[...,None,None],axis=-2)[...,0,:]
    return eligible.any(axis=-1),release.any(axis=-1),chosen


def evaluate(rows,sizes,gate,mode,cut):
    candidates,release,first = decide(rows,gate,mode,cut)
    shifted = release.copy()
    shifted[:,1:] &= ~release[:,:1]
    actual = field(first,'raw')
    wanted = sizes[:,None]*np.array([0,1,-1])
    good = shifted & (field(first,'early')==0) & (field(first,'link')>0) & (actual*wanted>0)
    accurate = good & (np.abs(actual-wanted)<=5.)
    timely = good & (field(first,'latency')<=5.)
    return np.stack([candidates,release,good,accurate,timely],axis=-1)


def report(records):
    n = pool.STOP-pool.START
    views = len(pool.run.base.VIEWS)
    if records.shape!=(n,views,len(pool.CASES),3,pool.MAX_ROWS,1+len(pool.FIELDS)):
        raise ValueError('bad replay shape')
    if not np.isfinite(records).all():
        raise ValueError('nonfinite observations')
    split = pool.CAL_STOP-pool.START
    calibrate = records[:split,:,:3,0].reshape(-1,3,*records.shape[-2:])
    sizes = np.repeat([pool.run.schedule(i)[1] for i in range(pool.CAL_STOP,pool.STOP)],views)
    tests = records[split:].reshape(-1,*records.shape[2:])
    reference = {}
    for gate in pool.GATES:
        for mode in ('first','repeat'):
            cut,worst = fit(calibrate,gate,mode)
            for j,case in enumerate(pool.CASES):
                outcome = evaluate(tests[:,j],sizes,gate,mode,cut)
                for scope in ('all','small','large'):
                    keep = (sizes<=25 if scope=='small' else sizes>=40 if scope=='large'
                            else np.ones_like(sizes,bool))
                    for k,arm in enumerate(('control','forward','backward')):
                        data = outcome[keep,k]
                        metric = data[:,2 if k else 1]
                        baseline = reference.setdefault((case,scope,arm),metric)
                        delta = 100.*(metric.astype(float)-baseline).reshape(-1,int(keep.sum())//10).mean(axis=1)
                        count,release,paired,accurate,timely = data.sum(axis=0)
                        yield dict(case=case,scope=scope,gate=gate,policy=mode,cut_s=round(cut,8),
                                   worst_calibration=worst,arm=arm,n=len(data),candidates=count,
                                   released=release,paired=paired if k else '',within5=accurate if k else '',
                                   by5s=timely if k else '',added=int((metric&~baseline).sum()),
                                   lost=int((baseline&~metric).sum()),delta_pp=round(delta.mean(),4),
                                   paired_se_pp=round(delta.std(ddof=1)/np.sqrt(len(delta)),4))


def read(path):
    with np.load(path,allow_pickle=False) as f:
        if (f['start'].item()!=pool.START or f['end'].item()!=pool.STOP or
                tuple(f['fields'])!=pool.FIELDS or tuple(f['gates'])!=pool.GATES or
                tuple(f['cases'])!=pool.CASES):
            raise ValueError('inconsistent archive')
        return f['rows']


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive',type=Path)
    p.add_argument('output',type=Path)
    a = p.parse_args()
    data = list(report(read(a.archive)))
    with a.output.open('x',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(data)
