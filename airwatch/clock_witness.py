"""What-if experiment with a second clock attached to synthetic position states."""
import argparse
import csv
from datetime import datetime
from pathlib import Path
import time

import numpy as np

from . import coherence_run as run
from . import geometry_control as geometry

# Per-sample RMS clock noise, independent missing probability, constant bias,
# bias jump, and whether the hypothetical witness repeats the declared time.
CLOCKS = {
    'independent':(.02,0.,0.,0.,False),
    'constant_bias':(.02,0.,.35,0.,False),
    'noise100':(.10,0.,0.,0.,False),
    'noise200':(.20,0.,0.,0.,False),
    'noise350':(.35,0.,0.,0.,False),
    'drop20':(.10,.20,0.,0.,False),
    'drop50':(.10,.50,0.,0.,False),
    'jump_early':(.10,0.,0.,-.25,False),
    'jump_late':(.10,0.,0.,.25,False),
    'echo':(.02,0.,0.,0.,True)}
VIEWS = (.10,1.)
ARMS = ('control','forward','backward')


def adjust(estimate,speed,before,declared,witness):
    """Fixed first-decision prefix only. Withhold if either side has too little support."""
    if (not np.isfinite([estimate,speed]).all() or speed<=0 or len(declared)!=len(witness)
            or not 3<=before<=len(witness)-3 or not np.isfinite(declared).all()
            or np.any(np.diff(declared)<=0)):
        raise ValueError('invalid prefix')
    difference = np.asarray(declared,float)-np.asarray(witness,float)
    pre = difference[:before]
    post = difference[before:]
    pre,post = pre[np.isfinite(pre)],post[np.isfinite(post)]
    if min(len(pre),len(post))<2:
        return None
    return float(estimate+speed*(np.median(post)-np.median(pre)))


def clocks(seed,source,selected,truth,start,lag):
    # Attach noisy timestamps at state generation. This oracle is a simulated
    # data provider. The decision stage receives no identity or age flags.
    rng = np.random.default_rng(seed+901)
    stamps = source['pulse']
    after = stamps>=start
    z = rng.normal(size=len(stamps))
    dropout = rng.random(len(stamps))
    readings = {}
    for clock,(sigma,loss,bias,jump,echo) in CLOCKS.items():
        result = {}
        for i,pair in selected.items():
            j = truth[i]
            if pair in result:
                raise ValueError('non-unique delivery')
            state = pair[0] if echo else stamps[j]-lag*after[j]
            result[pair] = (np.nan if dropout[j]<loss else
                            state+sigma*z[j]+bias+jump*after[j])
        readings[clock] = result
    return readings


def decisions(event,readings):
    if event is None:
        return dict.fromkeys(('original',*CLOCKS))
    first = event['first']
    n = event['updates'][0]['n']
    prefix = event['audit']
    keys = [(f[0],arrival) for f,arrival in zip(prefix['fixes'][:n],prefix['arrival'][:n],strict=True)]
    declared = [k[0] for k in keys]
    result = dict(original=first['estimate'])
    for name,values in readings.items():
        witness = [values[k] for k in keys]
        result[name] = adjust(first['estimate'],first['speed'],first['before'],declared,witness)
    return result


def experiment(seed,fraction):
    scene = geometry.scene(seed,fraction)
    for profile,start,source,events,truth in run.base.schedules(scene,geometry.NAME,seed,geometry.CASES):
        selected,_,_,_ = run.base.dispatch(scene,events,'key_carry')
        for lag in (0.,.5):
            data = source if lag==0 else geometry.aged(source,start)
            triplet = run.base.sample(scene,data,selected,truth,start,geometry.SHIFT,profile,seed,
                                      geometry.NAME,factory=run.base.Capture,audit=run.history)
            readings = clocks(seed,source,selected,truth,start,lag)
            events_by_arm = [triplet[k] for k in ('0','1','-1')]
            scores = [decisions(e,readings) for e in events_by_arm]
            for clock in scores[0]:
                for i,(name,sign) in enumerate(zip(ARMS,(0,1,-1),strict=True)):
                    event = events_by_arm[i]
                    estimate = scores[i][clock]
                    release = estimate is not None and abs(estimate)>15.
                    control = scores[0][clock]
                    quiet = control is None or abs(control)<=15.
                    correct = bool(sign and release and sign*estimate>0 and quiet and
                                   event['verified'] and not event['early'])
                    accurate = correct and abs(estimate-sign*geometry.SHIFT)<=5.
                    key = (fraction,profile,lag,clock,name)
                    yield key,(event is None,event is not None and estimate is None,
                               release,correct,accurate)


def study(folder,count,until):
    if count<=0 or count%3:
        raise ValueError('require balanced offset groups')
    groups = {}
    for seed in range(7500000,7500000+count):
        for f in VIEWS:
            if run.stopped(folder) or time.time()>=until:
                raise InterruptedError('stopped')
            for key,record in experiment(seed,f):
                groups.setdefault(key,[]).append(record)
    results = []
    for key,records in groups.items():
        f,case,lag,clock,arm = key
        if len(records)!=count:
            raise ValueError('incomplete draws')
        a = np.asarray(records,int)
        base = np.asarray(groups[f,case,lag,'original',arm],int)
        j = 2 if arm=='control' else 3
        changes = (a[:,j]-base[:,j]).reshape(-1,3).mean(axis=1)*100.
        missing,abstain,released,correct,accurate = map(int,a.sum(axis=0))
        results.append(dict(fraction=f,case=case,lag_s=lag,clock=clock,arm=arm,n=count,
                            no_candidate=missing,too_few_stamps=abstain,released=released,
                            paired=correct if j==3 else '',within5=accurate if j==3 else '',
                            delta_pp=round(changes.mean(),4),paired_se_pp=round(
                                changes.std(ddof=1)/np.sqrt(len(changes)),4) if len(changes)>1 else ''))
    return results


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--count',type=int,default=180)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=10800 or a.output.exists():
        p.error('fresh output and timezone-aware deadline within three hours required')
    rows = study(a.folder,a.count,a.until.timestamp())
    with a.output.open('x',newline='',encoding='utf8') as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
