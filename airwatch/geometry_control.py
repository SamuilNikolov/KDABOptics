"""Controlled sight-line experiment with matched timing and optical noise."""
import argparse
import csv
from datetime import datetime
import math
from pathlib import Path
import time

import numpy as np

from . import coherence as model
from . import coherence_report as report
from . import coherence_run as run
from .freshness_trials import normalize

RANGE = 1800.
SPEED = 60.
SHIFT = 30.
ANGLES = (.10,.20,.50,1.)
CASES = ('step','shared')
NAME = 'cross_60_1800'


def trajectory(t,fraction):
    """Hold slant range and speed fixed at the 8 s reference epoch."""
    if not 0<fraction<=1 or RANGE*fraction<80.:
        raise ValueError('impossible geometry')
    y = math.sqrt((RANGE*fraction)**2-80.**2)
    x = RANGE*math.sqrt(1.-fraction**2)
    return np.column_stack((x+SPEED*(t-8.),np.full_like(t,y),np.full_like(t,80.)))


def scene(seed,fraction):
    # Reuse the synthetic timing stream for every heading. No aircraft labels
    # or detector predictions from the weather study enter these rays.
    data = list(run.base.draw(NAME,seed,None,None))
    def position(t):
        return trajectory(np.asarray(t,float),fraction)
    frames = data[2]
    t = np.array([frame['t'] for frame in frames])
    noise = np.random.default_rng(seed).normal(0.,np.deg2rad(.02),(len(t),3))
    rays = normalize(normalize(position(t))+noise)
    for frame,ray in zip(frames,rays,strict=True):
        frame['observations'][0]['ray_enu'] = ray.tolist()
    # The camera delivery list must reference these exact frame objects.
    if not all(item[1] is frame for item,frame in zip(data[5],frames,strict=True)):
        raise ValueError('camera cache is not synchronized')
    data[0] = position
    return tuple(data)


def aged(source,onset):
    # Exact straight-line state age. Keep the report clocks, measurement errors,
    # delivered velocity and the actual camera track unchanged.
    velocity = np.array([SPEED,0.,0.])
    after = (source['pulse']>=onset)[:,None]
    return dict(source,point=source['point']-after*(SHIFT/SPEED)*velocity)


def simulate(seed,fraction):
    flight = scene(seed,fraction)
    out = []
    for case,start,source,events,truth in run.base.schedules(flight,NAME,seed,CASES):
        selected,_,_,_ = run.base.dispatch(flight,events,'key_carry')
        def replay(data):
            return run.base.sample(flight,data,selected,truth,start,SHIFT,case,seed,NAME,
                                   factory=run.base.Capture,audit=run.history)
        triplet = replay(source)
        rows = np.stack([run.outcome(triplet[k])[0] for k in ('0','1','-1')])
        if case=='step':
            reference = run.outcome(replay(aged(source,start))['0'])[0]
            if not np.array_equal(rows[2],reference):
                raise ValueError('age and displacement no longer produce identical evidence')
        out.append(rows)
    return np.stack(out)


def sample_rows(folder,count,until):
    if count<=0 or count%3:
        raise ValueError('need balanced timing offsets')
    run.verify(folder)
    samples = []
    for i in range(count):
        heading = []
        for f in ANGLES:
            if time.time()>=until or run.stopped(folder):
                raise InterruptedError('deadline or stop requested')
            heading.append(simulate(7200000+i,f))
        samples.append(heading)
    return np.stack(samples)


def results(rows,models):
    count = len(rows)
    scores = {}
    for i,f in enumerate(ANGLES):
        data = rows[:,i]
        for method,flags in model.screens(data,models):
            result = model.evaluate(data,flags,np.full(count,SHIFT))
            scores[method,f] = dict(false=result['false'],forward=result['paired'][...,0],
                                    backward=result['paired'][...,1],
                                    backward_release=flags[...,2],
                                    within5=result['within5'].mean(axis=2))
    return list(summary(scores,count))


def experiments(folder,count,until):
    rows = sample_rows(folder,count,until)
    return results(rows,report.calibrate(folder)[0])


def summary(scores,count):
    for (method,fraction),measures in scores.items():
        for j,case in enumerate(CASES):
            for name,values in measures.items():
                v = values[:,j].astype(float)
                difference = v-scores[method,ANGLES[0]][name][:,j]
                # Pair the identical timing draws and balance three onset offsets.
                blocks = difference.reshape(-1,3).mean(axis=1)*100
                factor = 2 if name=='within5' else 1
                yield dict(case=case,method=method,fraction=fraction,metric=name,
                           successes=int(v.sum()*factor),total=count*factor,
                           percent=round(100*v.mean(),4),change_pp=round(blocks.mean(),4),
                           se_pp=round(blocks.std(ddof=1)/np.sqrt(len(blocks)),4)
                           if len(blocks)>1 else '')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--count',type=int,default=180)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=10800 or a.output.exists():
        p.error('need a fresh output path and a timezone-aware deadline within three hours')
    rows = experiments(a.folder,a.count,a.until.timestamp())
    with a.output.open('x',encoding='utf8',newline='') as f:
        w = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
