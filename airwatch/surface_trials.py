"""Check touchdown references against a separately projected pavement feature."""
import argparse
from collections import Counter
import csv
from datetime import datetime,timezone
from pathlib import Path

import cv2
import numpy as np

from .flare_replay import estimate,conditions
from .flare_trials import TIMES,render
from .surface_reference import confirm,observe

TOLERANCES=(.05,.075,.10,.15)
CASES=('clear','zoom','rain_streaks','glare','blocked','paint_ends','no_band',
       'lost_band','parallel','small_switch','switched_edge','joint_switch','paint_switch',
       'small_joint')


def pavement(case):
    """Draw a parallel shaded strip before tires, rain and camera effects."""
    if case not in CASES:
        raise ValueError('unknown pavement')
    def draw(image,uv,s,distance,height,t):
        if case=='no_band' or (case=='lost_band' and t>0.):
            return
        def line(delta):
            a,b=uv([[s+x,distance+delta,-height] for x in (-60.,60.)])
            return a[1]+(np.arange(image.shape[1])-a[0])*(b[1]-a[1])/(b[0]-a[0])
        y=np.arange(len(image))[:,None]
        def band(offset,width,amplitude):
            center=line(offset)
            sigma=np.maximum(1.,abs(line(offset+width)-line(offset-width))*.5)
            d=abs((y-center)/sigma)
            pixels=d<=3.
            change=amplitude*np.exp(-.5*d[pixels]**2)
            image[pixels]=np.clip(image[pixels]+change[:,None],0.,255.)
        # Move both ground references as a deliberate failure control.
        late=t>0.
        moved={'joint_switch':36.,'small_joint':5.7}.get(case,0.)
        band(moved if late else 0.,5.2,-49.)
        if case=='parallel' and late:
            band(-22.,4.8,-48.)
        if case in ('paint_ends','paint_switch') and not late:
            band(16.,1.65,110.)
    return draw


def gather(images,times,aspect,track,approach,rollout,threshold):
    obs={i:observe(images[i],aspect[i],track,threshold) for i in [*approach,*rollout]}
    offsets={i:x.tire_offset for i,x in obs.items() if x is not None}
    _,raw,fit=estimate(offsets,times,approach,rollout)
    for tol in TOLERANCES:
        checked=confirm(obs,times,approach,rollout,tolerance=tol)
        yield tol,raw,fit,checked


def trial(seed,case):
    kind={'joint_switch':'switched_edge','paint_switch':'switched_edge',
          'small_joint':'small_switch'}.get(case,case)
    images=[]
    truth=[]
    for i in range(len(TIMES)):
        im,h,v=render(seed,i,kind,surface=pavement(case))
        images.append(im)
        truth.append(h)
    fit=range(20)
    ground=range(20,len(TIMES))
    for tol,raw,before,result in gather(images,TIMES,(TIMES+2.6)/3.4,7.59,fit,ground,None):
        def difference(data):
            return [float(abs(x-truth[i])) for i,x in data.items()]
        yield tol,difference(raw),before,difference(result.heights),result


def summarize(case,tol,start,samples):
    n=len(samples)
    raw=[x for row in samples for x in row[0]]
    checked=[x for row in samples for x in row[2]]
    counts=Counter(row[3].status for row in samples)
    before=[abs(row[1][1])*1000. for row in samples if row[1] is not None]
    after=[abs(row[3].fit[1])*1000. for row in samples if row[3].fit is not None]
    def pct(x,q):
        return round(float(np.percentile(x,q)),4) if x else None
    return dict(case=case,tolerance_m=tol,start=start,passes=n,scheduled=n*20,
                raw=len(raw),raw_over_20cm=sum(x>.20 for x in raw),
                before_fit=len(before),before_time_ms_p50=pct(before,50),
                **{k:counts[k] for k in ('sparse','unstable','switch','fit','accepted')},
                released=len(checked),over_20cm=sum(x>.20 for x in checked),
                error_m_p50=pct(checked,50),error_m_p95=pct(checked,95),
                time_ms_p50=pct(after,50),time_ms_p95=pct(after,95))


def field(images,times,aspects,track,approach,references,smoke):
    """Local single-pass check. No contact time or reference height enters the detector."""
    for name,rollout in references.items():
        sets={}
        for n,i in enumerate([*approach,*rollout]):
            for label,image in conditions(images[i],n):
                sets.setdefault(label,{})[i]=image
        for label,group in sets.items():
            for mode,threshold in [('fixed',43),('adaptive',None)]:
                for tol,raw,fit,result in gather(group,times,aspects,track,approach,rollout,threshold):
                    def ms(a):
                        return round((a[1]-smoke)*1000.,1) if a else None
                    delta=result.gap_change_m
                    yield dict(window=name,light=label,mode=mode,tolerance_m=tol,
                               frames=len(approach),rollout=len(rollout),raw=len(raw),
                               before_ms=ms(fit),approach_checks=result.approach_checks,
                               ground_checks=result.ground_checks,
                               change_m=round(delta,4) if delta is not None else None,
                               status=result.status,released=len(result.heights),
                               speed_mps=round(result.fit[0],4) if result.fit else None,
                               zero_ms=ms(result.fit))


def save(path,rows):
    rows=list(rows)
    with path.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('--start',type=int,default=92)
    p.add_argument('--runs',type=int,default=16)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    if (a.start<0 or not 1<=a.runs<=1024 or a.output.exists()
            or (a.until is not None and a.until.tzinfo is None)):
        p.error('need a new output and valid runs, seed and deadline')
    cv2.setNumThreads(1)
    output=[]
    for case in CASES:
        by_limit={k:[] for k in TOLERANCES}
        for seed in range(a.start,a.start+a.runs):
            if (any((d/'STOP').exists() for d in [*a.stop_dir,a.output.parent])
                    or (a.until is not None and datetime.now(timezone.utc)>=a.until)):
                raise SystemExit('stopped')
            for tol,*row in trial(seed,case):
                by_limit[tol].append(row)
        for tol,data in by_limit.items():
            output.append(summarize(case,tol,a.start,data))
        print(case,flush=True)
    save(a.output,output)


if __name__=='__main__':
    main()
