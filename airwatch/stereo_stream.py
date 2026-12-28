"""Replay two JPEG streams through concurrent tracking and a causal stereo fit."""
import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from optics import lens_from_record
from .pixel_audit import matched, pair, reference
from .pixel_tracks import pixels, select, Recognition


class Eye:
    def __init__(self,base,profile):
        self.meta=json.loads((base/'capture.json').read_text())
        self.images=iter(pixels(base,self.meta.pop('frames')))
        self.tracker=Recognition(profile)
        self.lens=lens_from_record(self.meta,0,True)

    def step(self,slot):
        s,im=next(self.images)
        if s!=slot:
            raise ValueError('timing benchmark requires complete paired images')
        rows=self.tracker.step(dict(self.meta,settled=True,time_s=s/30.),im)
        if self.tracker.epochs!=1:
            raise ValueError('tracker restarted')
        return [dict(track=r['track'],anchor_px=tuple(r['anchor_px']),
                     width_px=r['width_px'],model=r['model']) for r in rows]


def causal(times,points,now):
    """Fit the last two seconds with no future samples or extrapolated gaps."""
    t=np.asarray(times,float)-now
    p=np.asarray(points,float)
    if t.ndim!=1 or p.shape!=(len(t),3) or np.any(t>1.e-8) or np.any(np.diff(t)<=0):
        raise ValueError('expected ordered causal 3D samples')
    keep=t>=-2.
    dt=t[keep]
    if len(dt)<24 or dt[-1]<-.10 or dt[0]>-1.:
        return None
    A=np.column_stack((np.ones_like(dt),dt))
    x=p[keep]
    coef=np.linalg.lstsq(A,x,rcond=None)[0]
    err=np.linalg.norm(x-A@coef,axis=1)
    if (np.percentile(err,90)>15. or np.linalg.norm(coef[1])>110.
            or abs(coef[1,2])>12.):
        return None
    return coef


class Stream:
    def __init__(self,a,b):
        self.a,self.b=a,b
        self.initial=[]
        self.primary=None
        self.points=deque(maxlen=64)
        self.paired=0

    def step(self,slot,left,right):
        if slot<45:
            self.initial.append(dict(slot=slot,detections=left))
            return None
        if slot==45:
            self.primary=select(self.initial)
        r=[o for o in left if o['track']==self.primary]
        t=slot/30.
        if len(r)==1:
            second=dict(samples=[dict(slot=slot,detections=right)])
            _,found,_=matched((self.a,[(t,r[0])],{}),(self.b,[],second))
            if found:
                u=self.a.rays([r[0]['anchor_px']])[0][0]
                v=self.b.rays([found[0][1]['anchor_px']])[0][0]
                pt=pair.intersect(self.a.eye,u,self.b.eye,v).midpoint
                self.points.append((t,pt))
                self.paired+=1
        if not self.points or slot%3 or slot>435:
            return None
        return causal(*zip(*self.points),t)


def scheduling(cost_ms,hz=30):
    """FIFO latency at a fixed input cadence with no frame discard."""
    dt=1000./hz
    end=0.
    delay=[]
    for i,cost in enumerate(cost_ms):
        end=max(end,i*dt)+cost
        delay.append(end-i*dt)
    return np.asarray(delay)


def run(base,profile):
    eyes=[Eye(base/i,profile) for i in '01']
    stream=Stream(*[e.lens for e in eyes])
    costs=[]
    estimates=[]
    labels=[0,0]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for s in range(480):
            if s%30==0 and any((p/'STOP').exists() for p in
                                (base,base.parent.parent,base.parent.parent.parent)):
                raise InterruptedError('stopped')
            tic=perf_counter()
            jobs=[pool.submit(eye.step,s) for eye in eyes]
            rows=[job.result() for job in jobs]
            after=perf_counter()
            result=stream.step(s,*rows)
            end=perf_counter()
            costs.append([1000.*(end-tic),1000.*(end-after)])
            for i,view in enumerate(rows):
                labels[i]+=int(any(r['model'] is not None for r in view))
            if s>=45 and s<=435 and s%3==0:
                estimates.append(np.full((2,3),np.nan) if result is None else result)
    # No simulator references before this point.
    shot,sky,take=base.name.split('_')
    *_,(position,velocity)=reference(shot)
    along,_=pair.basis()
    result=np.array(estimates)
    ok=np.isfinite(result[:,0,0])
    def error(v):
        return round(float(np.abs(v[ok]).mean()),3) if ok.any() else None
    elapsed,overhead=np.array(costs).T
    fifo=scheduling(elapsed)
    return dict(scene=shot,sky=sky,take=take,profile=eyes[0].tracker.name,
                frames=len(fifo),pairs=stream.paired,solved=int(ok.sum()),
                along_m=error((result[:,0]-position)@along),
                up_m=error((result[:,0]-position)[:,2]),
                speed_mps=error((result[:,1]-velocity)@along),
                throughput_hz=round(1000./elapsed.mean(),2),
                fit_mean_ms=round(overhead.mean(),3),
                median_ms=round(np.median(elapsed),2),
                p95_ms=round(np.percentile(elapsed,95),2),
                late_frames=int((fifo>1000./30.).sum()),
                fifo_p95_ms=round(np.percentile(fifo,95),2),
                any_label_frames=labels)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('trials',type=Path,nargs='+')
    p.add_argument('--profile',choices=('auto','guarded','bundled'),default='auto')
    args=p.parse_args()
    cv2.setNumThreads(1)
    for base in args.trials:
        print(json.dumps(run(base,args.profile),allow_nan=False),flush=True)


if __name__=='__main__':
    main()
