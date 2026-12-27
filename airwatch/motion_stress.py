"""Calibrate repeated motion proposals against severity, direction and uncertainty."""
import argparse
import csv
from pathlib import Path

import numpy as np

from . import motion_screen as base

pool = base.pool
CASES = (*pool.CASES,'severe_clear')
PROFILES = {'ordinary':('step','shared','state_age'),
            'onset':(*pool.CASES[:3],'severe'),
            'both':CASES}


def value(rows,penalty):
    # Both raw displacement and sigma are lengths. The resulting score is
    # an equivalent time, not a probability or a measured state age.
    return ((abs(base.field(rows,'raw').astype(float))-penalty*base.field(rows,'sigma').astype(float))/
            np.maximum(8.,base.field(rows,'speed')))


def thresholds(controls,penalty,directed):
    valid = base.compatible(controls,'relaxed_contrast','repeat')
    scores = value(controls,penalty)
    positive = base.field(controls,'raw')>0
    def cutoff(mask,budget):
        top = np.where(mask,scores,0.).max(axis=-1)
        return max(0.,base.cutoff(top,mask.any(axis=-1),budget))
    if directed:
        limits = (cutoff(valid&positive,.005),cutoff(valid&~positive,.005))
    else:
        limits = (cutoff(valid,.01),)*2
    released = (valid & (scores>np.where(positive,*limits))).any(axis=-1)
    worst = int(released.sum(axis=0).max())
    if worst>len(controls)//100:
        raise ValueError('exceeded calibration budget')
    return limits,worst


def evaluate(rows,sizes,penalty,limits):
    active = base.compatible(rows,'relaxed_contrast','repeat')
    scores = value(rows,penalty)
    mask = active & (scores>np.where(base.field(rows,'raw')>0,*limits))
    flags = mask.any(axis=-1)
    first = np.take_along_axis(rows,mask.argmax(axis=-1)[...,None,None],axis=-2)[...,0,:]
    actual = base.field(first,'raw')
    wanted = sizes[:,None]*np.array([0.,1.,-1.])
    valid = (flags & ~flags[:,0:1] & (base.field(first,'early')==0) &
             (base.field(first,'link')>0) & (actual*wanted>0))
    accurate = valid & (np.abs(wanted-actual)<=5.)
    timely = valid & (base.field(first,'latency')<=5.)
    return np.stack([flags,valid,accurate,timely],axis=-1)


def report(records):
    n = pool.STOP-pool.START
    m = len(pool.run.base.VIEWS)
    if records.shape!=(n,m,len(CASES),3,pool.MAX_ROWS,1+len(pool.FIELDS)) or not np.isfinite(records).all():
        raise ValueError('unexpected motion records')
    split = pool.CAL_STOP-pool.START
    controls = records[:split,:,:,0].reshape(-1,len(CASES),*records.shape[-2:])
    tests = records[split:].reshape(-1,*records.shape[2:])
    sizes = np.repeat([pool.run.schedule(i)[1] for i in range(pool.CAL_STOP,pool.STOP)],m)
    blocks = (pool.STOP-pool.CAL_STOP)//18
    reference = {}
    for profile,names in PROFILES.items():
        subset = controls[:,[CASES.index(c) for c in names]]
        for penalty in (0.,1.96):
            for directed in (False,True):
                limits,worst = thresholds(subset,penalty,directed)
                for j,case in enumerate(CASES):
                    data = evaluate(tests[:,j],sizes,penalty,limits)
                    for scope,keep in (('all',sizes>0),('small',sizes<=25),('large',sizes>=40)):
                        for k,arm in enumerate(('control','forward','backward')):
                            scores = data[keep,k]
                            current = scores[:,int(k>0)]
                            prior = reference.setdefault((case,scope,arm),current)
                            delta = 100.*(current.astype(float)-prior).reshape(blocks,-1).mean(axis=1)
                            release,paired,within,timely = scores.sum(axis=0)
                            yield dict(calibration=profile,penalty=penalty,directed=int(directed),
                                       positive_cut_s=round(limits[0],8),negative_cut_s=round(limits[1],8),
                                       worst_calibration=worst,case=case,scope=scope,arm=arm,n=len(scores),
                                       released=release,paired=paired if k else '',
                                       within5=within if k else '',by5s=timely if k else '',
                                       added=int((current&~prior).sum()),lost=int((prior&~current).sum()),
                                       delta_pp=round(delta.mean(),4),
                                       paired_se_pp=round(delta.std(ddof=1)/np.sqrt(blocks),4))


def combine(onset,reverse):
    a = base.read(onset)
    with np.load(reverse,allow_pickle=False) as f:
        if (f['start'].item()!=pool.START or f['end'].item()!=pool.STOP or
                tuple(f['fields'])!=pool.FIELDS or tuple(f['gates'])!=pool.GATES or
                f['case'].item()!='severe_clear'):
            raise ValueError('unexpected archive')
        return np.concatenate((a,f['rows'][:,:,None]),axis=2)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('onset',type=Path)
    p.add_argument('reverse',type=Path)
    p.add_argument('output',type=Path)
    a = p.parse_args()
    rows = list(report(combine(a.onset,a.reverse)))
    with a.output.open('x',encoding='utf8',newline='') as f:
        w = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
