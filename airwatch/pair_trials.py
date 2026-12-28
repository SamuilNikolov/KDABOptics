"""Recombine recorded camera A with a simulated, independent camera B."""
import argparse
import csv
from pathlib import Path

import numpy as np

from . import strip_trials as replay
from .pair_motion import intersect, motion
from .strip_motion import compare
from sitegeo import runways

CASES = (('center',0),('slow',-1),('slow',1),('drift',-1),('drift',1))
LAYOUTS = (('across',1),('across',30),('across',100),('across',250),
           ('across',500),('along',250))
SENSORS = ('ideal_b','nominal','timing','pointing','wrong_b')
N = 16
GRID = np.arange(3,158)/10.
RADIUS = 12


def basis():
    """Use one shared nominal direction solely to lay out B and score errors."""
    heading = replay.unit(runways['07L'][1][:2])
    return np.array([*heading,0.]),np.array([heading[1],-heading[0],0.])


def noise(name,part):
    seed = int(replay.source.base.signature(['pair_exposure_v1',part,name])[:16],16)
    rng = np.random.default_rng(seed)
    return (rng.uniform(-1.,1.,(N,1)),rng.uniform(-.005,.005,(N,len(GRID))),
            rng.uniform(-1.,1.,(N,1,2)),rng.normal(size=(N,len(GRID),2)))


def observations(t,rays,identity):
    """Interpolate only between supported frames, preserve association audit."""
    hi = np.searchsorted(t,GRID).clip(1,len(t)-1)
    lo = hi-1
    step = t[hi]-t[lo]
    mix = (GRID-t[lo])/step
    result = replay.unit(rays[lo]+mix[:,None]*(rays[hi]-rays[lo]))
    return result,(mix>=0)&(mix<=1)&(step<=.25),~(identity[lo]&identity[hi])


def target(pos,start,sensor,jitter):
    clock,random_t,bias,pixels = jitter
    if sensor=='ideal_b':
        return pos(start+GRID)[None,:,:], np.zeros((1,len(GRID),2))
    if sensor not in SENSORS:
        raise ValueError('unknown sensor')
    lag = (.25 if sensor=='timing' else .020)*clock+random_t
    angle = np.deg2rad(.02*bias+.01*pixels)
    if sensor=='pointing':
        # Calibration drifts from zero between the two report windows.
        ramp = np.clip((GRID-6.5)/3.,0.,1.)
        angle = np.deg2rad(.08*bias*ramp[None,:,None]+.01*pixels)
    points = pos((start+GRID+lag).ravel()).reshape(N,len(GRID),3)
    if sensor=='wrong_b':
        # Deliberate switch to another point 40 m behind the intended one.
        points[:,GRID>=8.] -= 40.*basis()[0]
    return points,angle


def second(b,positions,angles):
    ray = replay.unit(positions-b)
    horizontal = replay.unit(np.cross(ray,[0.,0.,1.]))
    vertical = np.cross(horizontal,ray)
    perturbed = (ray+np.tan(angles[...,0:1])*horizontal+np.tan(angles[...,1:2])*vertical)
    return replay.unit(perturbed)


def series(a,u,keep,bad,b,v):
    pair = intersect(a,u,b,v)
    valid = pair.valid & keep
    xyz,velocity,ok = motion(np.where(valid[...,None],pair.midpoint,np.nan),.1,radius=RADIUS)
    wrong = np.lib.stride_tricks.sliding_window_view(
        valid&bad,2*RADIUS+1,axis=-1).any(axis=-1)
    return xyz,velocity,ok,wrong


def measure(est,truth,along,right):
    xyz,v,ok,wrong = est
    p0,v0 = truth
    err = (xyz-p0)[ok]
    def total(x):
        return round(float(np.abs(x).sum()),5)
    return dict(queries=ok.size,solved=int(ok.sum()),wrong_queries=int((wrong&ok).sum()),
                sum_along_m=total(err@along),sum_side_m=total(err@right),
                sum_up_m=total(err[:,2]),sum_speed_mps=total((v-v0)[ok]@along))


def reports(pos,start,draw,aged):
    t,q,keep,age,noise,_ = draw
    stamp = t-age*(t>=8.) if aged else t
    return pos(start+stamp.ravel()).reshape(noise.shape)+noise


def score(est,draw,points,along):
    xyz,v,ok,wrong = est
    t,q,keep = draw[:3]
    idx = (np.arange(len(t))%len(xyz))[:,None]
    delta = (points-xyz[idx,q])@along
    speed = v[idx,q]@along
    available = keep & ok[idx,q] & (speed>=8.)
    mixed = (wrong[idx,q] & available).any(axis=1)
    _,residual = compare(delta,speed,t,available)
    valid = np.isfinite(residual)
    good = valid & ~mixed
    # Adding a constant after the early window translates the late median
    # exactly. Clock fitting and association never see the injected value.
    ahead = good & (residual+40.>=20.)
    behind = good & (residual-40.<=-20.)
    accurate = abs(residual)<=10.
    return dict(trials=len(t),scored=int(valid.sum()),wrong_trials=int((valid&mixed).sum()),
                false_controls=int((valid&(abs(residual)>=20.)).sum()),
                positive=int(ahead.sum()),negative=int(behind.sum()),
                accurate_shifts=int(((ahead&accurate).sum()+(behind&accurate).sum())),
                sum_error_m=round(float(abs(residual[valid]).sum()),5))


def view_rows(scene,name,part):
    a = scene[1]
    start = scene[2][0]['t']
    along,right = basis()
    draw = replay.randomize(name,part)
    jitter = noise(name,part)
    for case,sign in CASES:
        pos,t,rays,identity = replay.track(scene,case,sign)
        u,keep,bad = observations(t,rays,identity)
        query = start+replay.QUERIES
        truth = pos(query),(pos(query+.05)-pos(query-.05))/.1
        variants = [('age' if aged else case,reports(pos,start,draw,aged))
                    for aged in ((False,True) if case=='center' else (False,))]
        for sensor in SENSORS:
            p,angle = target(pos,start,sensor,jitter)
            for direction,meters in LAYOUTS:
                b = a+meters*(right if direction=='across' else along)
                audit = bad | ((GRID>=8.) & (sensor=='wrong_b'))
                est = series(a,u,keep,audit,b,second(b,p,angle))
                stats = measure(est,truth,along,right)
                for label,points in variants:
                    yield dict(partition=part,view=name,case=label,side=sign,
                               sensor=sensor,orientation=direction,baseline_m=meters,
                               **stats,**score(est,draw,points,along))


def run(cache,destination,part,stop=None):
    names = (sorted(replay.source.base.clips('train')) if part=='development'
             else replay.source.base.VIEWS)
    fleet = replay.source.base.Fleet()
    rows = []
    for name in names:
        if stop and stop.exists():
            raise RuntimeError('stopped before completing all views')
        scene = replay.source.base.draw(name,31000013,cache,fleet)
        rows.extend(view_rows(scene,name,part))
        print(part,len(rows),flush=True)
    destination.parent.mkdir(exist_ok=True,parents=True)
    temp = destination.with_suffix('.part')
    with temp.open('w',encoding='utf8',newline='') as f:
        out = csv.DictWriter(f,fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)
    temp.replace(destination)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('csv',type=Path)
    p.add_argument('partition',choices=('development','evaluation'))
    p.add_argument('--stop',type=Path)
    args=p.parse_args()
    run(args.cache,args.csv,args.partition,args.stop)
