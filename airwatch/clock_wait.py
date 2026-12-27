"""Bounded waiting for a missing synthetic state clock. No future camera frames."""
import argparse
import csv
from datetime import datetime
from functools import partial
import math
from pathlib import Path
import time

import numpy as np

from . import clock_gaps as gaps
from . import clock_precheck as early
from . import coherence_run as run
from . import geometry_control as geometry
from .freshness import Fix
from .freshness_trials import timeline


OPTIONS = ((0.,'hold'),(1.5,'nearest'),(1.5,'linear'),(3.5,'nearest'),(3.5,'linear'))


def schedule(scene,selected):
    # Use the same queue and release policy as the replay. Placeholder points
    # have no role in the ordering of these delivered, distinct report epochs.
    packets = {i:(Fix(t,r,(0.,0.,0.),.6),None) for i,(t,r) in selected.items()}
    return [(now,selected[i]) for now,i in timeline(scene,packets,np.zeros(len(scene[7]),bool),1)]


def wait_for(rows,readings,budget,method):
    """For each report compute the stamp and earliest permitted real release."""
    if (budget,method) not in OPTIONS:
        raise ValueError('unsupported waiting rule')
    stamps = {}
    ready = {}
    prior = None
    watermark = last = -math.inf
    for i,(now,key) in enumerate(rows):
        epoch = key[0]
        if now<last or (i and epoch<=rows[i-1][1][0]):
            raise ValueError('unordered input')
        last = now
        value = readings[key]
        delivery = now
        if math.isfinite(value):
            prior = (epoch,epoch-value)
        elif prior and epoch-prior[0]<=3.5:
            age = prior[1]
            if budget:
                delivery = now+budget
                for j in range(i+1,len(rows)):
                    arrived,next_key = rows[j]
                    if arrived>delivery:
                        break
                    later = readings[next_key]
                    if math.isfinite(later):
                        delivery = arrived
                        weight = (epoch-prior[0])/(next_key[0]-prior[0])
                        if method=='nearest':
                            weight = float(weight>.5)
                        age += weight*((next_key[0]-later)-age)
                        break
            value = epoch-age
        stamps[key] = value
        watermark = max(watermark,delivery)
        ready[key] = watermark
    return stamps,ready


def score(triplet,ready,end):
    # The optical gate still sees exactly the camera prefix at original release.
    # Only the second-clock evidence can arrive later. Charge that wait, then
    # censor decisions outside the episode before calculating paired success.
    scored,extra,expired,delays = {},[],[],[]
    for arm in ('0','1','-1'):
        e = triplet[arm]
        wait = delay = np.nan
        lost = False
        if e is not None:
            first = e['first']
            audit = e['audit']
            k = e['updates'][0]['n']-1
            when = ready[first['epoch'],audit['arrival'][k]]
            wait = when-first['decision']
            if wait<0:
                raise ValueError('negative waiting time')
            delay = e['delay']+wait
            lost = when>end
        scored[arm] = None if lost else e
        extra.append(wait)
        delays.append(delay)
        expired.append(lost)
    return np.column_stack((early.outcome(scored),expired,extra,delays))


def trial(seed,stop):
    scene = geometry.scene(seed,1.)
    for case,start,source,events,truth in run.base.schedules(scene,geometry.NAME,seed,geometry.CASES):
        selected,_,_,_ = run.base.dispatch(scene,events,'key_carry')
        rows = schedule(scene,selected)
        for offset in gaps.stagger.OFFSETS:
            boundary = start+(offset or 0.)
            lag = .5 if offset is not None else 0.
            data = geometry.aged(source,boundary) if lag else source
            stamps = gaps.stagger.witness(seed,source,selected,truth,boundary,lag)['gap']
            for budget,method in OPTIONS:
                if stop():
                    raise InterruptedError('requested stop')
                readings,ready = wait_for(rows,stamps,budget,method)
                triplet = run.base.sample(scene,data,selected,truth,start,geometry.SHIFT,case,seed,
                    geometry.NAME,factory=partial(early.Precheck,'raw',readings),audit=run.history)
                yield (case,'none' if offset is None else offset,budget,method),score(
                    triplet,ready,scene[2][0]['t']+16.)


def study(folder,count,until):
    if count<9 or count%9:
        raise ValueError('need balanced groups of nine')
    def stop():
        return time.time()>=until or run.stopped(folder) or (folder/'coherence'/'STOP').exists()
    groups = {}
    for i in range(count):
        for key,records in trial(gaps.stagger.FIRST_SEED+i,stop):
            groups.setdefault(key,[]).append(records)
        if (i+1)%30==0:
            print('Completed waiting draws',i+1,flush=True)
    for (case,offset,budget,method),records in groups.items():
        data = np.stack(records)
        base = np.stack(groups[case,offset,0.,'hold'])
        for i,arm in enumerate(('control','forward','backward')):
            missing,_,release,paired,within,expired,wait,delay = data[:,i].T
            col = 3 if i else 2
            a,b = data[:,i,col],base[:,i,col]
            dt = 100.*(a-b).reshape(-1,3).mean(axis=1)
            def quantile(x,q):
                return round(float(np.quantile(x,q)),4) if len(x) else ''
            yield dict(case=case,offset=offset,budget_s=budget,method=method,arm=arm,n=count,
                       candidates=count-int(missing.sum()),expired=int(expired.sum()),
                       released=int(release.sum()),paired=int(paired.sum()) if i else '',
                       within5=int(within.sum()) if i else '',
                       median_delay_s=quantile(delay[paired==1],.5),
                       p95_delay_s=quantile(delay[paired==1],.95),
                       p95_wait_s=quantile(wait[missing==0],.95),
                       added=int((a>b).sum()),lost=int((a<b).sum()),
                       delta_pp=round(dt.mean(),4),
                       paired_se_pp=round(dt.std(ddof=1)/np.sqrt(len(dt)),4))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--count',type=int,default=180)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=10800 or a.output.exists():
        p.error('fresh output and timezone-aware deadline within three hours required')
    data = list(study(a.folder,a.count,a.until.timestamp()))
    with a.output.open('x',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(data)
