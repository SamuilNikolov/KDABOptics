"""Controlled optical zoom study with an independent 3D landmark projection."""
import argparse
import csv
from pathlib import Path

import numpy as np

from .gear_aspect import aspect_range


def camera(x,d,z,yaw,focal):
    """Project gear landmarks in a camera aimed at the main-gear midpoint."""
    horizontal=np.hypot(x,d)
    depth=np.hypot(horizontal,z)
    def landmark(dx,dy):
        u=(x*dy-d*dx)/horizontal
        return focal*u/(depth-(x*dx+d*dy)/depth)
    c,s=np.cos(yaw),np.sin(yaw)
    a=7.59/2
    return np.stack((landmark(-a*s,-a*c),landmark(a*s,a*c),landmark(12.64*c,-12.64*s)))


def study(n=2048,seed=260365):
    if n<=0:
        raise ValueError('empty study')
    rng=np.random.default_rng(seed)
    def sample(low,high):
        return rng.uniform(low,high,(n,1))
    t=np.arange(-10.,11.)
    d=240.
    center=sample(1500.,1800.)
    speed=sample(60.,75.)
    x=center-speed*t
    z=(x+sample(100.,300.))*np.tan(np.deg2rad(sample(2.5,3.5)))-sample(2.,12.)
    yaw=np.deg2rad(sample(-1.,1.))
    base=sample(24000.,32000.)
    zoom=base*(1.+sample(-.05,.05)*t/10.)
    noise=rng.normal(size=(3,n,len(t)))
    for case in ('still','zoom','zoom_noise','zoom_yaw','combined'):
        lens=base if case=='still' else zoom
        angle=yaw if case in ('zoom_yaw','combined') else 0.
        uv=camera(x,d,z,angle,lens)
        if case in ('zoom_noise','combined'):
            uv+=noise
        a,b,nose=uv
        g=aspect_range(a,b,nose,offset=d,track=7.59,wheelbase=12.64)
        for method in ('aspect','fixed','logged'):
            if method=='aspect':
                r=g.forward_m
            else:
                k=7.59*(base if method=='fixed' else lens)/(b-a)
                r=np.where(k>2*d,.5*(k+np.sqrt(np.maximum(k*k-4*d*d,0.))),np.nan)
            keep=np.isfinite(r).all(axis=1)
            dr=r[keep].mean(axis=1)-center[keep,0]
            dv=-(r[keep]@t)/np.dot(t,t)-speed[keep,0]
            row=dict(case=case,method=method,seed=seed,passes=n,scored=int(keep.sum()))
            for key,error in [('range_m',dr),('speed_kt',dv*3600/1852)]:
                row['median_'+key],row['p95_'+key]=np.round(np.percentile(abs(error),[50,95]),3)
            yield row


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    data=list(study())
    with p.parse_args().csv.open('x',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]))
        w.writeheader()
        w.writerows(data)
