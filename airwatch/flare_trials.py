"""Blind pixel test of a narrow, retrospective touchdown ruler on artificial targets."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from .flare_ruler import detect,gauge,reference,clearance,descent

CASES=('clear','zoom','rain_streaks','glare','blocked','small_switch','switched_edge','aspect_error')
TIMES=np.r_[np.linspace(-.67,-.03,20),np.linspace(.81,1.09,9)]


def render(seed,index,case,*,surface=None):
    """Project two pairs of tire disks and a parallel verge through a panning lens."""
    rng=np.random.default_rng(seed)
    t=TIMES[index]
    distance=rng.uniform(226.,246.)
    speed=rng.uniform(68.,73.)
    cross=rng.uniform(2.5,2.7)
    velocity=rng.uniform(.8,1.35)
    angle=rng.uniform(-.012,.012)
    lens=rng.uniform(13900.,14700.)
    zoom=rng.choice([-1.,1.])*.055*t
    if case!='clear':
        lens*=1.+zoom
    # Camera geometry and vertical motion are never supplied to the pixel detector.
    z=4.3
    s=speed*(t+cross)
    h=max(-t*velocity,0.)
    target=np.array([s,distance,h-z])
    axis=target/np.linalg.norm(target)
    right=np.array([-distance,s,0.])/np.hypot(distance,s)
    up=np.cross(axis,right)
    ca,sa=np.cos(angle),np.sin(angle)
    rotation=np.stack((ca*right+sa*up,sa*right-ca*up,axis))
    center=np.array([490.+120*np.sin(t*3+seed),91.+14*np.sin(t*6+seed)])
    def uv(points):
        points=np.asarray(points)@rotation.T
        return center+lens*points[...,:2]/points[...,2,None]

    # The wrong-edge control moves only the reference during rollout.
    edge=23. if t<0 else {'small_switch':30.,'switched_edge':67.}.get(case,23.)
    ends=uv([[s+x,distance+edge,-z] for x in (-60.,60.)])
    im=np.full((180,960,3),115,np.uint8)
    # Extend the projected straight line across the full crop, including
    # backgrounds much farther from the runway than the wheel targets.
    u=np.array([-1.,961.])
    m=(ends[1,1]-ends[0,1])/(ends[1,0]-ends[0,0])
    line=np.column_stack((u,ends[0,1]+m*(u-ends[0,0])))
    poly=np.rint(np.vstack((line,[961,-200],[-1,-200]))).astype(np.int32)
    cv2.fillConvexPoly(im,poly,(83,119,104),lineType=cv2.LINE_AA)
    if surface is not None:
        surface(im,uv,s,distance,z,t)
    for y in (-3.795,3.795):
        # Deliberately simplified silhouettes. Each disk is 1.20 m across.
        p=target+[0,y,.60]
        radius=int(round(.60*lens/(p@axis)))
        for dx in (-.20,.20):
            xy=uv(p)+[dx*lens/(p@axis),0.]
            cv2.circle(im,tuple(np.rint(xy).astype(int)),radius,(33,26,23),-1,cv2.LINE_AA)
    if case=='blocked' and index%3==0:
        cv2.rectangle(im,(240,0),(505,179),(142,150,156),-1)
    noise=np.random.default_rng(10000+seed*100+index)
    if case=='rain_streaks':
        for x,y in noise.integers([0,0],[960,180],(160,2)):
            cv2.line(im,(x,y),(x-3,y+13),(175,175,175),1,cv2.LINE_AA)
        im=cv2.convertScaleAbs(im,alpha=.84,beta=12)
    if case=='glare':
        ramp=np.linspace(0.,1.,960)[None,:,None]
        im=np.clip(im*.72+ramp*[26,43,65],0,255).astype(np.uint8)
    im=cv2.GaussianBlur(im,(7,7),1.35)
    im=np.clip(im.astype(np.float32)+noise.normal(0.,1.8,im.shape),0,255).astype(np.uint8)
    return im,h,velocity


def trial(seed,case,adaptive=False):
    # Shared approximate aspect schedule, independent of this pass's draw.
    offsets=[]
    truth=[]
    for i,t in enumerate(TIMES):
        im,h,v=render(seed,i,case)
        measure=detect(im,None if adaptive else 43)
        k=(t+2.6)/(3.9 if case=='aspect_error' else 3.4)
        offsets.append(gauge(measure,k,7.59) if measure is not None else None)
        truth.append(h)
    zero=reference([o for o,t in zip(offsets,TIMES,strict=True) if o is not None and t>0])
    pairs=[(t,clearance(o,zero),h) for t,o,h in zip(TIMES,offsets,truth,strict=True) if t<0]
    good=[(t,x) for t,x,_ in pairs if x is not None]
    fit=descent(*zip(*good)) if good else None
    errors=[abs(x-h) for _,x,h in pairs if x is not None]
    return errors,None if fit is None else (abs(fit[0]-v),abs(fit[1])*1000.)


def rows(n,adaptive=False,start=0):
    def pct(data,q):
        return round(float(np.percentile(data,q)),4) if data else None
    for case in CASES:
        results=[trial(seed,case,adaptive) for seed in range(start,start+n)]
        errors=[v for values,_ in results for v in values]
        fits=[fit for _,fit in results if fit is not None]
        yield dict(case=case,adaptive=int(adaptive),first_seed=start,passes=n,
                   samples=n*int((TIMES<0).sum()),measured=len(errors),
                   median_m=pct(errors,50),p95_m=pct(errors,95),over_20cm=sum(v>.2 for v in errors),
                   solved=len(fits),vertical_mae_mps=round(float(np.mean([r[0] for r in fits])),4)
                   if fits else None,median_ms=pct([r[1] for r in fits],50),
                   p95_ms=pct([r[1] for r in fits],95))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    p.add_argument('--adaptive',action='store_true')
    p.add_argument('--start',type=int,default=0)
    p.add_argument('--runs',type=int,default=32,choices=range(1,129),metavar='1..128')
    args=p.parse_args()
    cv2.setNumThreads(1)
    results=[]
    for row in rows(args.runs,args.adaptive,args.start):
        print(row,flush=True)
        results.append(row)
    with args.csv.open('x',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)
