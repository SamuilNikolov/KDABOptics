"""Controlled 1 Hz optical comparison of constant displacement and constant state age."""
import argparse
import csv
from datetime import datetime
from pathlib import Path
import time

import numpy as np

from . import coherence_run as run

MOTION = dict(straight=(0.,0.),accelerate=(2.,0.),brake=(-2.,0.),
              turn3=(0.,3.),turn6=(0.,6.))
FRACTIONS = (.1,1.)
WINDOWS = (4,8)
RULES = ('current','delayed')
TRUTH = ('clean','shift','stale_position','stale_both')


def path(t,fraction,accel,rate):
    """Metres and seconds. The turn rate is in degrees per second."""
    if accel and rate:
        raise ValueError('separate changes in speed and heading')
    if not .05<=fraction<=1:
        raise ValueError('invalid sight line')
    t = np.asarray(t,float)
    origin = np.array([1800.*np.sqrt(1.-fraction**2),np.sqrt((1800.*fraction)**2-80.**2)])
    omega = np.radians(rate)
    if omega:
        angle = omega*t
        delta = np.stack([np.sin(angle),1.-np.cos(angle)],axis=-1)*60./omega
        velocity = np.stack([np.cos(angle),np.sin(angle)],axis=-1)*60.
    else:
        delta = np.stack([60.*t+.5*accel*t*t,np.zeros_like(t)],axis=-1)
        velocity = np.stack([60.+accel*t,np.zeros_like(t)],axis=-1)
    return origin+delta,velocity


def unit(v):
    norm = np.linalg.norm(v,axis=-1,keepdims=True)
    if not np.isfinite(v).all() or np.any(norm<1e-6):
        raise ValueError('invalid vector')
    return v/norm


def observations(seed,count,fraction,motion):
    """Matched noise, timestamps, missing observations and true ray for all four arms."""
    rng = np.random.default_rng(seed)
    t = np.arange(8)[None,:]+rng.uniform(.5,1.,(count,1))+rng.uniform(-.05,.05,(count,8))
    keep = rng.random(t.shape)>=.15
    jitter = rng.normal(0.,.085,t.shape)+rng.uniform(-.055,.055,(count,1))
    error = rng.normal(0.,3.,(*t.shape,2))
    for j in range(1,t.shape[1]):
        rho = .9**((t[:,j]-t[:,j-1])/.2)
        error[:,j] = rho[:,None]*error[:,j-1]+np.sqrt(1.-rho**2)[:,None]*error[:,j]
    vnoise = rng.normal(0.,.45,error.shape)
    xy,_ = path(t,fraction,*MOTION[motion])
    ray = unit(unit(xy)+rng.normal(0.,np.radians(.02),xy.shape))
    normal = np.stack([ray[...,1],-ray[...,0]],axis=-1)
    p,v = path(t-jitter,fraction,*MOTION[motion])
    old,slow = path(t-jitter-.5,fraction,*MOTION[motion])
    moved = p-30.*unit(v)
    if motion=='straight':
        np.testing.assert_allclose(moved,old,atol=1e-9,rtol=0.)
        old = moved
    for label,(point,velocity) in zip(TRUTH,((p,v),(moved,v),(old,v),(old,slow)),strict=True):
        yield label,(t,keep,normal,point+error,velocity+vnoise)


def dot(a,b):
    return np.sum(a*b,axis=-1)


def costs(t,keep,normal,point,velocity,rule):
    """Score two unknown amplitudes. No onset, range truth or motion labels enter the fit."""
    if rule not in RULES:
        raise ValueError('unknown rule')
    n = keep.sum(axis=1,keepdims=True)
    dt = t-np.sum(t*keep,axis=1,keepdims=True)/np.maximum(1,n)
    dt *= keep
    accel = np.sum(dt[...,None]*velocity,axis=1)/np.maximum(.01,np.sum(dt**2,axis=1,keepdims=True))
    y = dot(normal,point)
    projected = dot(normal,velocity)
    weight = keep/(9.+(.09*projected)**2+(.00035*np.linalg.norm(point,axis=-1))**2)
    def sumw(a):
        return np.sum(a*weight,axis=1)
    # The two models predict the position at image time by moving the report
    # either d metres along its current direction or tau seconds in time.
    a = dot(normal,unit(velocity))
    b = .5*dot(normal,accel[:,None,:])*(1. if rule=='delayed' else -1.)
    base = sumw(y*y)
    # Match the time grid in nominal distance (60 m/s times 12.5 ms).
    d = .75*np.round(np.clip(-sumw(y*a)/np.maximum(1e-9,sumw(a*a)),0.,90.)/.75)
    shift = sumw((y+d[:,None]*a)**2)
    # Profile lag on a 12.5 ms grid. Evaluate the quartic without a [draw,time,lag] array.
    tau = np.linspace(0.,1.5,121)[None,:]
    coefficients = (base,2*sumw(y*projected),sumw(projected**2+2*y*b),
                    2*sumw(projected*b),sumw(b*b))
    curve = coefficients[-1][:,None]
    for term in reversed(coefficients[:-1]):
        curve = curve*tau+term[:,None]
    age = curve.min(axis=1)
    return n[:,0],base,shift,age


def decision(scores,margin):
    n,base,shift,age = scores
    useful = (n>=3)&(base-np.minimum(shift,age)>9.)
    vote = np.where(shift+margin<age,1,np.where(age+margin<shift,-1,0))
    return np.where(useful,vote,0)


def study(folder,count,until):
    if not 1<=count<=20000:
        raise ValueError('choose 1 to 20000 paired draws')
    rows = []
    for f in FRACTIONS:
        for motion in MOTION:
            for label,values in observations(8113101,count,f,motion):
                initial = {}
                for width in WINDOWS:
                    if run.stopped(folder) or time.time()>=until:
                        raise InterruptedError('stopped')
                    for rule in RULES:
                        scores = costs(*(x[:,:width] for x in values),rule)
                        for margin in (0.,1.):
                            choices = decision(scores,margin)
                            expected = {'clean':0,'shift':1}.get(label,-1)
                            correct = (choices==expected).astype(int)
                            baseline = initial.setdefault((rule,margin),correct)
                            paired = 100.*(correct-baseline)
                            rows.append(dict(fraction=f,motion=motion,truth=label,samples=width,
                                rule=rule,margin=margin,total=count,
                                shift=int(np.sum(choices==1)),age=int(np.sum(choices==-1)),
                                abstain=int(np.sum(choices==0)),too_few=int(np.sum(scores[0]<3)),
                                correct=int(correct.sum()),delta_vs_four_pp=round(paired.mean(),4),
                                paired_se_pp=round(paired.std(ddof=1)/np.sqrt(count),4)
                                if count>1 else ''))
    return rows


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--count',type=int,default=3000)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=10800 or a.output.exists():
        p.error('fresh output and timezone-aware deadline within three hours required')
    rows = study(a.folder,a.count,a.until.timestamp())
    with a.output.open('x',encoding='utf8',newline='') as out:
        w = csv.DictWriter(out,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
