"""Check a projected stripe on top of the pavement and tire replay."""
import argparse
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path

import cv2
import numpy as np

from .surface_trials import pavement,save
from .flare_trials import render,TIMES
from .stripe_reference import observe,compare

CASES=('clear','zoom','rain_streaks','glare','blocked','joint','shared','missing','lost','duplicate')


def surface(case):
    base=pavement('small_joint' if case in ('joint','shared') else 'zoom')
    def draw(image,uv,s,distance,height,t):
        base(image,uv,s,distance,height,t)
        if case=='missing' or (case=='lost' and t>0.):
            return
        def line(delta):
            a,b=uv([[s+x,distance+delta,-height] for x in (-60.,60.)])
            return a[1]+(np.arange(image.shape[1])-a[0])*(b[1]-a[1])/(b[0]-a[0])
        def stripe(offset):
            dy=np.arange(len(image))[:,None]-line(offset)
            inside=abs(dy)<3.5
            value=image[inside]+105.*np.exp(-.5*(dy[inside]/1.1)**2)[:,None]
            image[inside]=np.clip(value,0.,255.)
        stripe(-24.+(4.6 if t>0. and case=='shared' else 0.))
        if t>0. and case=='duplicate':
            stripe(-42.)
    return draw


def trial(seed,case):
    if case not in CASES:
        raise ValueError('invalid stripe trial')
    scene='small_switch' if case in ('joint','shared') else case
    observations={}
    truth={}
    for i,t in enumerate(TIMES):
        im,h,_=render(seed,i,scene,surface=surface(case))
        observations[i]=observe(im,(t+2.6)/3.4,7.59,None)
        truth[i]=h
    base,check,points,fit=compare(observations,TIMES,range(20),range(20,len(TIMES)))
    def error(rows):
        return [abs(truth[j]-v) for j,v in rows.items()]
    return base,check,fit,error(base.heights),error(points)


def summarize(case,start,rows):
    def q(data,pct=50):
        return round(float(np.percentile(data,pct)),5) if data else None
    before=[abs(a.fit[1])*1000. for a,*_ in rows if a.fit]
    after=[abs(f[1])*1000. for _,_,f,_,_ in rows if f]
    statuses=Counter(b.status for _,b,*_ in rows)
    gap=[b.gap_change_m for _,b,*_ in rows if b.gap_change_m is not None]
    initial=[x for row in rows for x in row[3]]
    final=[x for row in rows for x in row[4]]
    return dict(case=case,start=start,passes=len(rows),scheduled=20*len(rows),
                baseline=len(before),initial_heights=len(initial),initial_error_m_p95=q(initial,95),
                initial_time_ms_p50=q(before),
                **{k:statuses[k] for k in ('sparse','unstable','switch','fit','accepted')},
                stripe_change_m_p50=q([abs(x) for x in gap]),combined=len(after),
                released=len(final),error_m_p95=q(final,95),time_ms_p50=q(after),
                time_ms_p95=q(after,95))


def field(images,times,aspects,track,approach,references):
    """Aggregate output only. This test receives neither radio nor smoke timestamps."""
    for mode,threshold in [('fixed',43),('adaptive',None)]:
        obs={i:observe(image,aspects[i],track,threshold) for i,image in images.items()}
        for name,ground in references.items():
            a,b,h,fit=compare(obs,times,approach,ground)
            yield dict(mode=mode,window=name,approach=len(approach),rollout=len(ground),
                       before=a.status,baseline_heights=len(a.heights),stripe=b.status,
                       stripe_approach=b.approach_checks,stripe_rollout=b.ground_checks,
                       combined=int(fit is not None),released=len(h))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--runs',type=int,default=12)
    p.add_argument('--start',type=int,default=4011)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    if (a.start<0 or not 1<=a.runs<=512 or a.output.exists()
            or (a.until is not None and a.until.tzinfo is None)):
        p.error('need a new output, valid seeds and a UTC offset for any deadline')
    cv2.setNumThreads(1)
    results=[]
    for case in CASES:
        rows=[]
        for seed in range(a.start,a.start+a.runs):
            if (any((d/'STOP').exists() for d in [*a.stop_dir,a.output.parent])
                    or (a.until is not None and datetime.now(timezone.utc)>=a.until)):
                raise SystemExit('stopped')
            rows.append(trial(seed,case))
        results.append(summarize(case,a.start,rows))
        print(case,flush=True)
    save(a.output,results)


if __name__=='__main__':
    main()
