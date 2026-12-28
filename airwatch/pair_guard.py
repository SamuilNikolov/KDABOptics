"""Test if camera-only motion continuity can veto a bad cross-camera match."""
import argparse
import csv
from pathlib import Path
import warnings

import numpy as np

from . import pair_trials as study
from .pair_motion import intersect

CASES = ('center','slow','drift','age','pointing','switch','blend')
LAYOUTS = (-500,-250,-100,100,250,500)


def check_continuity(position):
    """Check every candidate boundary at 10 Hz. No time of change supplied.

    Predict the same midpoint independently from ten points on either
    side. The intercept contrast vanishes for any quadratic trajectory.
    A veto only withholds the replay, never declares an identity.
    """
    x = np.asarray(position,float)
    if x.ndim<1 or x.shape[-1]<20:
        raise ValueError('need at least two seconds at 10 Hz')
    t = np.arange(-9.5,10.,1.)
    weight = np.sign(t)*(.1-5.*(abs(t)-5.)/82.5)
    contrast = np.lib.stride_tricks.sliding_window_view(x,20,axis=-1)@weight
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore',message='All-NaN slice encountered',category=RuntimeWarning)
        median = np.nanmedian(contrast,axis=-1,keepdims=True)
        mad = np.nanmedian(abs(contrast-median),axis=-1)
        maximum = np.nanmax(abs(contrast),axis=-1)
    usable = np.isfinite(contrast).mean(axis=-1)>=.8
    return usable & (maximum<=np.maximum(10.,6.*1.4826*mad))


def check_closure(x,v):
    """Vectorized five-second closure rule used in the one-camera replay."""
    x,v = np.asarray(x,float),np.asarray(v,float)
    if x.shape!=v.shape or x.ndim<1 or x.shape[-1]<55:
        raise ValueError('need matching station and velocity series longer than 5 s')
    error = abs(x[...,50:]-x[...,:-50]-2.5*(v[...,50:]+v[...,:-50]))
    ok = np.isfinite(error)
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore',message='All-NaN slice encountered',category=RuntimeWarning)
        p85 = np.nanpercentile(np.where(ok,error,np.nan),85,axis=-1)
    return (ok.mean(axis=-1)>=.6) & (ok.sum(axis=-1)>=5) & (p85<=15.)


def view(scene,name,part):
    start = scene[2][0]['t']
    a = scene[1]
    along,right = study.basis()
    phase = 'guard_v1_'+name
    draw = study.replay.randomize(phase,part)
    jitter = study.noise(phase,part)
    for case in CASES:
        for side in ((-1,1) if case in ('slow','drift','switch','blend') else (0,)):
            pos,t,rays,ident = study.replay.track(scene,case,side)
            u,keep,bad = study.observations(t,rays,ident)
            reports = study.reports(pos,start,draw,case=='age')
            p,angles = study.target(pos,start,'pointing' if case=='pointing' else 'nominal',jitter)
            if case in ('switch','blend'):
                weight = ((study.GRID>=8.).astype(float) if case=='switch' else
                          np.clip((study.GRID-6.5)/3.,0.,1.))
                p += 40.*side*weight[None,:,None]*along
                bad = bad | (weight>0)
            for baseline in LAYOUTS:
                b = a+baseline*right
                v = study.second(b,p,angles)
                pair = intersect(a,u,b,v)
                position = np.where(keep,pair.midpoint@along,np.nan)
                allow = check_continuity(position)
                xyz,speed,ok,wrong = study.series(a,u,keep,bad,b,v)
                closed = check_closure(xyz@along,speed@along)
                for method,passed in [('direct',np.ones_like(allow)),('continuity',allow),
                                      ('joint',allow&closed)]:
                    accept = ok & passed[:,None]
                    result = study.score((xyz,speed,accept,wrong),draw,reports,along)
                    yield dict(partition=part,view=name,case=case,side=side,baseline_m=baseline,
                               method=method,accepted_clips=int(passed.sum()),**result)


def run(cache,out,part,stop):
    names = (sorted(study.replay.source.base.clips('train')) if part=='development'
             else study.replay.source.base.VIEWS)
    fleet = study.replay.source.base.Fleet()
    rows = []
    for name in names:
        if stop and stop.exists():
            raise RuntimeError('study stopped')
        scene = study.replay.source.base.draw(name,31000013,cache,fleet)
        rows.extend(view(scene,name,part))
    out.parent.mkdir(parents=True,exist_ok=True)
    tmp=out.with_suffix('.part')
    with tmp.open('w',newline='',encoding='utf8') as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(out)
    print(part,len(rows))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('partition',choices=('development','evaluation'))
    parser.add_argument('--stop',type=Path)
    args=parser.parse_args()
    run(args.cache,args.out,args.partition,args.stop)
