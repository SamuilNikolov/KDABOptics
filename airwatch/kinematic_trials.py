"""One target, no peers or external age tag. Compare velocity and bearing evidence."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
from statistics import median

import numpy as np

from .freshness_trials import draw,normalize,signature
from .gateway_bound_trials import observations
from .kinematic_clock import Bearing,METHODS,cost_bank,infer
from .latency_bank import histories

PATHS = ('level','accelerating','curved','turn','transition')
VIEWS = ('radial','crossing')
PROFILES = ('ordinary','hidden','recovery','age_only')
SHIFTS = (0,-25,25)


def geometry(path,view,distance=1500.):
    if path not in PATHS or view not in VIEWS:
        raise ValueError('unknown geometry')
    angle = np.deg2rad(10. if view=='radial' else 85.)
    mid = distance*np.array([np.cos(angle),np.sin(angle),0.])+np.array([0.,0.,100.])
    def position(t):
        u = np.asarray(t)-8.
        x,y = 40.*u,np.zeros_like(u)
        if path=='accelerating':
            x += 1.25*u**2
        elif path=='curved':
            y += .8*u**2
        elif path=='turn':
            x = 1000.*np.sin(.04*u)
            y = 1000.*(1.-np.cos(.04*u))
        elif path=='transition':
            x += 1.25*np.maximum(0.,u)**2
        return mid+np.column_stack((x,y,np.zeros_like(u)))
    return position


def analytic(seed,path,view,distance=1500.,angle_sd=.02):
    # Every geometry uses the same noise, release and loss schedules per seed.
    scene = list(draw('cross_40_750',seed,Path('.'),None))
    scene[0] = geometry(path,view,distance)
    rng = np.random.default_rng(int(signature(['kinematic',seed])[:16],16))
    times = np.array([r['t'] for r in scene[2]])
    rays = normalize(normalize(scene[0](times))+rng.normal(0.,np.deg2rad(angle_sd),(len(times),3)))
    for r,b in zip(scene[2],rays,strict=True):
        r['observations'][0]['ray_enu'] = b.tolist()
    return tuple(scene)


def track(scene):
    start = scene[2][0]['t']
    # Single analytical target. Take every third 30 Hz exposure.
    return [Bearing(frame['t']-start,now-start,tuple(frame['observations'][0]['ray_enu']))
            for now,frame in scene[5][::3] if len(frame['observations'])==1]


def assess(scene,name,trace,rays,until=16.,methods=METHODS):
    histories_by_shift = {s:observations(scene,name,trace,s,until)[0] for s in SHIFTS}
    for mode in methods:
        bank = cost_bank(histories_by_shift[0],rays,until,mode)
        for scale in (3.75,2.58):
            label = mode if scale==3.75 else mode+'_258'
            answers = {s:infer(rows,until,bank,scale) for s,rows in histories_by_shift.items()}
            yield from compare(answers,label)


def compare(answers,mode):
    for s in SHIFTS[1:]:
        a = answers[s]
        ctrl = answers[0]
        for rule in ('motion','image'):
            image = rule=='image'
            false = bool(ctrl and (ctrl.image if image else ctrl.sign))
            raw = bool(a and (a.image if image else a.sign))
            correct = bool(raw and not false and s*a.sign>0)
            yield dict(mode=mode,rule=rule,shift=s,valid=a is not None,false=false,raw=raw,
                       correct=correct,within5=correct and abs(a.estimate-s)<=5.,
                       opposite=bool(raw and s*a.sign<0),covered=bool(a and a.low<=s<=a.high),
                       width=a.high-a.low if a else None,lag=a.lag if a else None,
                       error=abs(a.estimate-s) if a else None,
                       scatter=a.scatter if a else None,
                       lag_width=a.lag_width if a else None)


def records(seed,methods=METHODS):
    for path in PATHS:
        for view in VIEWS:
            scene = analytic(seed,path,view)
            rays = track(scene)
            for p,start,extra,raw,repeats in histories(scene,seed,'solo'):
                if p not in PROFILES:
                    continue
                true_lag = {'ordinary':0.,'recovery':-extra}.get(p,extra)
                for row in assess(scene,'solo',(start,raw,repeats),rays,methods=methods):
                    row['lag_error'] = abs(row['lag']-true_lag) if row['lag'] is not None else None
                    yield path,view,p,row


def summarize(grouped):
    for (path,view,p,mode,rule),values in sorted(grouped.items()):
        controls = [r for r in values if r['shift']==25]
        if [r['false'] for r in controls]!=[r['false'] for r in values if r['shift']==-25]:
            raise ValueError('unpaired controls')
        row = dict(path=path,view=view,profile=p,mode=mode,rule=rule,
                   controls=len(controls),n=len(values),false=sum(r['false'] for r in controls))
        for k in ('valid','raw','correct','within5','opposite','covered'):
            row[k] = sum(r[k] for r in values)
        for k in ('width','lag_error','lag_width','scatter','error'):
            stats = [r[k] for r in values if r[k] is not None]
            row[k+'_p50'] = round(median(stats),5) if stats else ''
        for s,tag in [(25,'forward'),(-25,'backward')]:
            row[tag] = sum(r['correct'] for r in values if r['shift']==s)
        yield row


def run(first,count,methods=METHODS):
    data = defaultdict(list)
    for seed in range(first,first+count):
        for path,view,p,r in records(seed,methods):
            data[path,view,p,r['mode'],r['rule']].append(r)
        if (seed-first)%4==0:
            print('Completed',seed,flush=True)
    return list(summarize(data))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('dest',type=Path)
    p.add_argument('--first',type=int,default=690000)
    p.add_argument('--count',type=int,default=64)
    p.add_argument('--methods',choices=METHODS,nargs='+',default=METHODS)
    a = p.parse_args()
    if not 1<=a.count<=256 or a.dest.exists():
        p.error('choose a new file and 1 to 256 seed blocks')
    rows = run(a.first,a.count,a.methods)
    with a.dest.open('x',encoding='utf8',newline='') as f:
        w = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
