"""Straight-track ambiguity audit on already linked measurements, no association."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import backward_model as model
from .age_results import ratio
from .receiver_results import save
from .split_scan_model import owners

SPEEDS = (40.,70.)
SAMPLES = 80
OFFSETS = (5,10,15)
CAPS = (17,27)
STEPS = max(CAPS)+max(OFFSETS)
N = 16


def ceiling(offset,width,false_rate):
    """Maximum hit fraction with common nuisance draws and uniform shifted support."""
    if not 0.<=false_rate<=1. or offset<0 or width<=0:
        raise ValueError('invalid hypothesis overlap')
    return min(1.,offset/width+false_rate)


def tracks(speed):
    """Generate each unique observable history once. Hypotheses only index them."""
    rng = np.random.default_rng(866000+int(speed))
    t = np.arange(N,dtype=float)
    # Constant true velocity. Shared exposure, position and reported velocity errors.
    x = np.zeros((SAMPLES,STEPS,N,14))
    x[:,:,:,0] = 1.
    x[:,:,0,1] = 1.
    x[:,:,:,2] = t
    exposure = t+rng.uniform(-.05,.05,(SAMPLES,1,N))
    x[:,:,:,9] = exposure
    distance = rng.uniform(1200.,3500.,(SAMPLES,1,1))
    optical = (exposure-8.)*speed+distance*rng.normal(0.,.00035,exposure.shape)
    length = np.hypot(distance,optical)
    sight = np.zeros((SAMPLES,1,N,3))
    sight[:,:,:,0] = optical/length
    sight[:,:,:,1] = distance/length
    age = .15+.1*np.arange(STEPS)[None,:,None]
    jitter = rng.normal(0.,.09,exposure.shape)
    x[:,:,:,3] = speed*(t-8.-.25-jitter-age*(t>=7.))
    x[:,:,:,4] = distance
    x[:,:,:,3:6] += rng.normal(0.,3.,(SAMPLES,1,N,3))
    drift = rng.uniform(-3.25,3.25,(SAMPLES,1,1))*np.clip((t-6.)/2.,0.,1.)
    x[:,:,:,6] = speed+drift
    x[:,:,:,6:9] += rng.normal(0.,.45,(SAMPLES,1,N,3))
    u = x[:,:,:,6:9]
    u = u/np.linalg.norm(u,axis=3,keepdims=True)
    normal = u-(sight*u).sum(3,keepdims=True)*sight
    x[:,:,:,13] = np.linalg.norm(normal,axis=3)
    x[:,:,:,10:13] = normal/x[:,:,:,13,None]
    return x.reshape(-1,14),np.full(SAMPLES*STEPS,N,int)


def compare(hit,width,offset):
    if hit.shape!=(SAMPLES,STEPS) or hit.dtype!=bool:
        raise ValueError('one binary decision per apparent lag')
    control = hit[:,:width]
    shifted = hit[:,offset:offset+width]
    overlap = max(0,width-offset)
    if not np.array_equal(control[:,offset:offset+overlap],shifted[:,:overlap]):
        raise ValueError('identical observations gave different decisions')
    supported = shifted&~control
    row = dict(n=control.size,identical=overlap*SAMPLES,distinct=(width-overlap)*SAMPLES)
    for name,flag in (('negative_control',control),('behind',shifted),('supported',supported)):
        row[name] = int(flag.sum())
        row[name+'_pct'],row[name+'_se'] = ratio(flag.sum(1),np.full(SAMPLES,width))
    row['bound_pct'] = round(100.*ceiling(offset,width,control.mean()),4)
    row['bound_at_one_pct'] = round(100.*ceiling(offset,width,.01),4)
    if row['behind_pct']>row['bound_pct']+.0001:
        raise ValueError('violated overlap bound')
    return row


def results(spec,ref):
    for speed in SPEEDS:
        rows,ns = tracks(speed)
        for mode,key,end,p in model.streams(rows,ns,spec,ref):
            owner = owners(ns)[end]
            j = np.full(len(ns),len(end),int)
            np.minimum.at(j,owner,np.arange(len(end)))
            neg = np.r_[p<0.,False][j]
            after = np.r_[rows[end,2]>=7.,False][j]
            # Only a first negative call at or after the common transition counts.
            hit = (neg&after).reshape(SAMPLES,STEPS)
            for width in CAPS:
                for offset in OFFSETS:
                    yield dict(mode=mode,method=key,speed_mps=speed,lag_cap_s=(width+1)/10.,
                               amount_m=offset*speed/10.,**compare(hit,width,offset))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    spec = model.validate(json.loads(a.model.read_text()))
    ref = model.prior.validate(json.loads(model.prior.MODEL.read_text()))
    save(a.out,results(spec,ref))
