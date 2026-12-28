"""Projected close neighbors for the fragment rule, conditioning on correct locks."""
import argparse
import csv
from pathlib import Path

import numpy as np

from optics import Lens,axes
from .fragment_guard import compare,features
from .live_pair import HZ


def cameras():
    lenses=[]
    for side in (-1,1):
        lens=Lens(None,dict(size=[1280,720],principal_px=[639.5,359.5],projection=1,
                            k=[0.]*4,fov=8.,fit=1))
        lens.eye=np.array([10.*np.sqrt(2.)*side,0.,0.])
        lens.R=axes(0.)
        lenses.append(lens)
    return lenses


def project(lenses,position,width,noise):
    eyes=[]
    for i,lens in enumerate(lenses):
        xy,visible=lens.project(position)
        if not visible.all():
            raise ValueError('point out of frame')
        w=width*lens.f/position[:,1]
        eyes.append([dict(anchor_px=uv,width_px=span)
                     for uv,span in zip(xy+noise[:,i],w,strict=True)])
    return features(lenses,[(s,*obs) for s,obs in enumerate(zip(*eyes,strict=True))])


def trial(lenses,case,distance,sigma,seed):
    t=np.arange(2*HZ)/HZ-1.
    origin=np.column_stack((t*6.,distance+t*2.,np.zeros_like(t)))
    # Widths describe apparent detections and can be narrower than wingspan.
    large,small,across,depth,relative={
        'fragment':(8.,4.,6.6,0.,0.),
        'parallel':(32.,11.,22.,45.,0.),
        'crossing':(32.,11.,22.,45.,12.),
        'partial_neighbor':(8.,4.,6.6,16.,0.),
        'indistinguishable':(8.,4.,6.6,7.,0.)
    }[case]
    offset=np.column_stack((across+relative*t,np.full_like(t,depth),np.zeros_like(t)))
    noise=np.random.default_rng(seed).normal(0.,sigma,(2,len(t),2,2))
    a=project(lenses,origin+offset,small,noise[0])
    b=project(lenses,origin,large,noise[1])
    return compare((60,a),(60,b),60)


def rows():
    lenses=cameras()
    for case in ('fragment','parallel','crossing','partial_neighbor','indistinguishable'):
        for distance in (800,1600):
            for sigma in (0.,.25,1.):
                runs=[trial(lenses,case,distance,sigma,n) for n in range(32 if sigma else 1)]
                yield dict(case=case,range_m=distance,sigma_px=sigma,runs=len(runs),
                           image=sum('image' in r for r in runs),
                           stereo=sum('stereo' in r for r in runs))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    results=list(rows())
    with p.parse_args().csv.open('x',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)
