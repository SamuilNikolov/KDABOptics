"""Measure what remains observable after two synthetic effects cancel."""
import argparse
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import time

import numpy as np

from . import age_cancel_trials as study
from .age_results import ratio
from .freshness import Fix
from .freshness_trials import timeline
from .receiver_results import save


def residuals(reference,source,j,amount,sign):
    if not np.array_equal(reference['pulse'],source['pulse']) or sign not in (-1,1):
        raise ValueError('mismatched trajectory')
    p = source['point'][j]+sign*amount*source['axis'][j]-reference['point'][j]
    v = source['velocity'][j]-reference['velocity'][j]
    return np.linalg.norm(p,axis=1),np.linalg.norm(v,axis=1)


def cases(scene,name,seed):
    series = list(study.conditions_for(scene,name,seed))
    _,baseline,keep,lookup,change,amount,_ = series[1]
    packets = {i:(Fix(epoch,arrival,None,.6),None) for i,(epoch,arrival) in keep.items()}
    end = scene[2][0]['t']+16.
    selected = [lookup[i] for now,i in timeline(scene,packets,np.zeros(len(scene[7]),bool),1)
                if now<=end and baseline['pulse'][lookup[i]]>=change]
    for (delay,offset),stream in zip(study.CASES,series,strict=True):
        if offset!=0.:
            continue
        source = stream[1]
        if stream[2]!=keep or stream[4]!=change or stream[5]!=amount:
            raise ValueError('different matched histories')
        for sign in (1,-1):
            dp,dv = residuals(baseline,source,selected,amount,sign)
            for phase,take in (('first',slice(1)),('all',slice(None))):
                yield (delay,sign,phase),(amount,dp[take],dv[take])


def summarize(records):
    for (delay,sign,phase),items in records.items():
        def blocks(x):
            return np.asarray(x).reshape(10,-1).sum(1)
        size,dist,speed = zip(*items,strict=True)
        p,v = np.concatenate(dist),np.concatenate(speed)
        count = blocks([len(x) for x in dist])
        close = blocks([int((x<=3.).sum()) for x in dist])
        both = blocks([int(((x<=3.)&(y<=.5)).sum()) for x,y in zip(dist,speed,strict=True)])
        joint,jse = ratio(both,count)
        low,se = ratio(close,count)
        yield dict(extra_age_s=delay,sign='ahead' if sign>0 else 'behind',phase=phase,
                   histories=len(size),available=sum(bool(len(x)) for x in dist),reports=len(p),
                   mean_shift_m=float(np.mean(size)),min_shift_m=min(size),max_shift_m=max(size),
                   median_gap_m=float(np.median(p)),p90_gap_m=float(np.percentile(p,90)),
                   median_gap_mps=float(np.median(v)),p90_gap_mps=float(np.percentile(v,90)),
                   close=int(close.sum()),close_pct=low,close_se=se,
                   both=int(both.sum()),both_pct=joint,both_se=jse)


def results(cache,folder,deadline):
    role,start,n = study.SETS['test']
    fleet = study.Fleet()
    records = defaultdict(list)
    for seed in range(start,start+n):
        if time.time()>=deadline or (folder/'STOP').exists() or (folder.parent/'STOP').exists():
            raise RuntimeError('geometry study stopped')
        for name in study.clips(role):
            scene = study.draw(name,seed,cache,fleet)
            for key,values in cases(scene,name,seed):
                records[key].append(values)
    yield from summarize(records)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    save(a.out,results(a.cache,a.folder,a.until.timestamp()))
