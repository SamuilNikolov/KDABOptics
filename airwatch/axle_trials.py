"""Camera-only sensitivity check on analytic head-on passes, with no radio input."""
import argparse
import csv
from pathlib import Path
import numpy as np

from .axle_range import far_station

CONDITIONS = ('ideal','pixel','yaw','zoom','mixed','mixed_zoom_log')


def experiment(n=2048,seed=615053):
    """Same paths and noise per condition. All dimensions in metres and seconds.

    A level pinhole camera follows the aircraft by panning and pitching to
    centre the axle. Endpoints are projected separately in 3D. The inverse
    has a simpler flat-world geometry. A constant 3 degree assumption is
    tested separately for altitude. The simulated camera is above ground.
    """
    if n < 1:
        raise ValueError('at least one pass required')
    rng=np.random.default_rng(seed)
    sample=lambda a,b:rng.uniform(a,b,size=(n,1))
    t=np.linspace(-4,4,81)[None,:]
    track=7.59
    v=sample(55,80)
    offset=sample(180,350)
    centre=sample(1200,2200)
    horizontal=centre-v*t
    grade=sample(2.5,3.5)
    intercept=sample(100,300)
    height=(horizontal-intercept)*np.tan(np.deg2rad(grade))
    vertical=height-sample(2,12)
    distance=np.hypot(horizontal,offset)
    depth=np.hypot(distance,vertical)
    yaw=np.deg2rad(sample(-4,4))
    zoom=1+sample(-.05,.05)*t/4
    focal=sample(22000,32000)
    noise=rng.normal(0,1.,size=depth.shape)
    for condition in CONDITIONS:
        angle=yaw if condition in ('yaw','mixed','mixed_zoom_log') else 0.
        lens=focal*zoom if condition in ('zoom','mixed','mixed_zoom_log') else focal
        # Axle endpoints in camera coordinates after pointing at their midpoint.
        dx,dy=.5*track*np.sin(angle),.5*track*np.cos(angle)
        side=(horizontal*dy-offset*dx)/distance
        forward=(horizontal*dx+offset*dy)/depth
        width=lens*side*(1/(depth+forward)+1/(depth-forward))
        if condition!='ideal':
            width+=noise
        estimate_lens=lens if condition=='mixed_zoom_log' else focal
        k=estimate_lens*track/width
        usable=((width>0)&(k>2*offset)).all(axis=1)
        # The scalar-geometry inverse is applied to every pass and every frame.
        station=np.asarray([far_station(width[i],track,
                                np.broadcast_to(estimate_lens,width.shape)[i]
                                if condition=='mixed_zoom_log' else float(focal[i,0]),
                                float(offset[i,0]),0.) for i in np.where(usable)[0]])
        if not len(station):
            raise ValueError('no usable passes')
        pos=-station.mean(1)
        speed=(station*t).sum(1)/np.square(t).sum()
        z=(pos-200.)*np.tan(np.deg2rad(3.))
        row=dict(condition=condition,seed=seed,passes=n,used=len(pos))
        for name,e in [('range_m',pos-centre[usable,0]),('speed_kt',(speed-v[usable,0])*3600/1852),
                       ('scenario_ft',(z-height[usable,len(t[0])//2])/.3048)]:
            row['median_abs_'+name],row['p95_abs_'+name]=np.round(np.percentile(abs(e),[50,95]),3)
        yield row


def write(path):
    result=list(experiment())
    with path.open('w',newline='',encoding='utf8') as dest:
        w=csv.DictWriter(dest,fieldnames=list(result[0]))
        w.writeheader()
        w.writerows(result)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    write(p.parse_args().csv)
