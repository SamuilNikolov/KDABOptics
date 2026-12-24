"""Apply the single-target optical clock model to actual cached synthetic detections."""
import argparse
from collections import defaultdict
from dataclasses import replace
import csv
from pathlib import Path

from flight import Fleet
from .freshness_trials import SharedCamera,clips,draw,score,timeline
from .kinematic_clock import METHODS,EXPERIMENTS
from .kinematic_stream import ClockMonitor
from .kinematic_trials import PROFILES,SHIFTS,compare,summarize
from .latency_bank import histories


def trial(scene,start,raw,repeats,models=METHODS):
    end = scene[2][0]['t']+16.
    camera = SharedCamera()
    inputs = iter(sorted(scene[5],key=lambda x:x[0]))
    frame = next(inputs,None)
    monitors = {s:ClockMonitor(models=()) for s in SHIFTS}
    last = None
    for now,i in timeline(scene,raw,repeats,1):
        if now>end:
            break
        while frame and frame[0]<=now:
            camera.add(frame[1],frame[0])
            frame = next(inputs,None)
        camera.cache.clear()
        f,points = raw[i]
        last = float(scene[7][i])
        for s,monitor in monitors.items():
            monitor.push(replace(f,point=points[s]),camera,now)
    outputs = {s:m.evaluate(end,models) for s,m in monitors.items()}
    # Audit each distinct association used in the retained history only after
    # the detector is done. No labels or references are passed to the model.
    verified = {}
    for s,monitor in monitors.items():
        links = {obs.link:r for obs,r in zip(monitor.history,monitor.audit,strict=True) if obs.link}
        verified[s] = bool(links) and all(
            score(scene,[dict(r,t=scene[2][0]['t']+7.,alert=True)],'clean',0)['identity']=='verified'
            for r in links.values())
    for m in models:
        answers = {s:x[m] for s,x in outputs.items()}
        for r in compare(answers,m):
            visual = r['rule']=='image' or m in ('phase','kinematic','capped')
            bad = r['raw'] and visual and not verified[r['shift']]
            if bad or last is None or last<start:
                r.update(correct=False,within5=False)
            yield dict(r,identity_failed=bad)


def run(folder,first,count,models=METHODS):
    fleet = Fleet()
    groups = defaultdict(list)
    for seed in range(first,first+count):
        for name in sorted(clips()):
            scene = draw(name,seed,folder,fleet)
            _,weather,phase,kind = name.split('_')
            for p,start,extra,raw,repeats in histories(scene,seed,name):
                if p not in PROFILES:
                    continue
                true_lag = {'ordinary':0.,'recovery':-extra}.get(p,extra)
                for row in trial(scene,start,raw,repeats,models):
                    row['lag_error'] = abs(row['lag']-true_lag) if row['lag'] is not None else None
                    for dimension,label in [('all','all'),('phase',phase),('weather',weather),('type',kind)]:
                        groups[dimension,label,p,row['mode'],row['rule']].append(row)
        print('Completed',seed,flush=True)
    for row in summarize(groups):
        dimension,label = row.pop('path'),row.pop('view')
        group = groups[dimension,label,row['profile'],row['mode'],row['rule']]
        yield dict(dimension=dimension,label=label,identity_failed=sum(v['identity_failed'] for v in group),**row)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('dest',type=Path)
    p.add_argument('--first',type=int,default=710000)
    p.add_argument('--count',type=int,default=16)
    p.add_argument('--models',nargs='+',choices=EXPERIMENTS,default=METHODS)
    a = p.parse_args()
    if not 1<=a.count<=64 or a.dest.exists():
        p.error('choose a new file and 1 to 64 seed blocks')
    rows = list(run(a.cache,a.first,a.count,a.models))
    with a.dest.open('x',encoding='utf8',newline='') as f:
        w = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
