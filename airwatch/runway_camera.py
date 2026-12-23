"""Test signed discrepancy intervals over synthetic optical histories with runway membership assumed."""
import argparse
from datetime import datetime
from itertools import product
from math import isfinite
from pathlib import Path

import numpy as np

from flight import Fleet
from sitegeo import llh,enu
from . import gate_camera,local_replay,runway_bounds as model,sight_trial
from .pass_protocol import fingerprint_file
from .reserve_protocol import PROJECT
from .step_replay import verified_clip

CASES = ('noisy','delay','range25','range50','range100','range150','up10','up25','up50',
         'late_range150','late_up25')
FIXED = 20
TOL = 1.e-6


def design(source):
    prior,tasks = sight_trial.design(source)
    files = dict(prior['code'])
    for p in ('airwatch/runway_bounds.py','airwatch/runway_camera.py','docs/RUNWAY_BOUNDS.md','sitegeo.py'):
        files[p] = fingerprint_file(PROJECT/p)
    return dict(experiment='runway911',split='development',code=files,clips=prior['clips'],
                tasks=prior['tasks'],profiles=prior['profiles'],cases=list(CASES),widths=list(model.WIDTHS),
                channels=list(model.CHANNELS),rules={k:list(v) for k,v in model.RULES.items()},
                angle=model.ANGLE,speed=model.SPEED,vertical=model.VERTICAL,fixed=FIXED),tasks


def inputs(fleet,clip,spec):
    state = gate_camera.measurements(fleet,clip,spec)
    _,t,p,late,_,_,noise = (x[-45:] for x in state[:7])
    eye = np.asarray(clip['eye'])
    sign = (-1)**spec['seed']
    base,shifted,dt = [],[],[]
    for c in CASES:
        lag = c=='delay' or c.startswith('late_')
        b = late if lag else p
        key = c.removeprefix('late_')
        a = b.copy()
        if key.startswith('range'):
            a += sign*int(key[5:])*(b-eye)/np.linalg.norm(b-eye,axis=1,keepdims=True)
        elif key.startswith('up'):
            a[:,2] += sign*int(key[2:])
        base.append(b)
        shifted.append(a)
        dt.append(.2 if lag else 0.)
    shifted = np.stack(shifted)
    x = llh(shifted+noise)
    return t,enu(*np.moveaxis(x,-1,0)),np.stack(base),shifted,np.array(dt)


def infer(t,reports,frames,eye):
    idx,exposure,rays,mask = sight_trial.observations(frames,eye,t)
    b = model.solve(eye,rays,mask)
    results = {}
    for k in model.RULES:
        lo,hi = model.compare(b,reports,eye,exposure-t,k)
        results[k] = lo,hi,model.first_signed(t,lo,hi)
    return idx,exposure,b,results


def audit(fleet,clip,t,reports,base,shifted,lag,inferred):
    idx,exposure,b,results = inferred
    eye = np.asarray(clip['eye'])
    point = fleet.at(exposure)[clip['actor']][:,:3]
    sight = (point-eye)/np.linalg.norm(point-eye,axis=1,keepdims=True)
    # Membership is evaluated against every mapped strip, without an aircraft-to-runway lookup.
    start,axes,lengths = model.coordinates()
    locations = np.einsum('tri,rai->tra',point[:,None,:2]-start,axes)
    along,cross = np.moveaxis(locations,-1,0)
    mapped = ((along>=0.)&(along<=lengths)&(abs(cross)<=np.array(model.WIDTHS)[:,None,None])).any(axis=2)
    measured = np.zeros(len(t),bool)
    for i,j in enumerate(idx):
        for o,actor in zip(clip['optical'][j]['observations'],clip['targets'][j],strict=True):
            u = np.asarray(o['ray_enu'])
            angle = np.degrees(np.arctan2(np.linalg.norm(np.cross(sight[i],u)),sight[i]@u))
            measured[i] |= actor==clip['actor'] and angle<=model.ANGLE
    camera = mapped&measured
    optical_target = model.components(point,eye)
    if np.any(camera&(~(b.count>0)|np.any((b.lower>optical_target+TOL)|(b.upper<optical_target-TOL),axis=2))):
        raise ValueError('lost target despite runway and angle support')
    target = model.components(shifted,eye)-model.components(base,eye)
    errors = np.linalg.norm(reports-shifted,axis=2)
    motion = np.stack([np.linalg.norm(base-point,axis=2),abs(base[:,:,2]-point[:,2])],axis=-1)
    start_time = clip['optical'][0]['t']+7.
    rows = []
    for rule,(noise,clock) in model.RULES.items():
        lo,hi,first = results[rule]
        pos = errors<=noise
        moving = motion<=(exposure-t+clock)[:,None]*[model.SPEED,model.VERTICAL]+TOL
        timing = moving&(lag<=clock)[:,None,None]
        valid = (pos[:,None,:,None]&camera[None,:,:,None]&timing[:,None])
        if np.any(valid&~((lo<=target[:,None]+TOL)&(hi>=target[:,None]-TOL))):
            raise ValueError('conditional discrepancy coverage failed')
        possible = model.triples(t,np.moveaxis(valid,2,3)).any(axis=-1)
        for i,j,k in product(range(len(CASES)),range(len(model.WIDTHS)),range(2)):
            s = valid[i,j,:,k]
            def snapshot(h,n):
                if h<0 or not b.count[j,h]:
                    return None
                sub = slice(h+1-n,h+1)
                return dict(packet=int(h),time=float(exposure[h]-start_time),low=float(lo[i,j,h,k]),
                            high=float(hi[i,j,h,k]),truth=float(target[i,h,k]),valid=bool(s[sub].all()),
                            optical=bool(camera[j,sub].all()),sensor=bool(pos[i,sub].all()),
                            motion=bool(timing[i,sub,k].all()))
            rows.append(dict(ready=int((b.count[j]>0).sum()),valid=int(s.sum()),possible=bool(possible[i,j,k]),
                             first=snapshot(first[i,j,k],3),fixed=snapshot(FIXED,1)))
    return rows


def evaluate(fleet,clip,spec):
    t,p,base,shifted,lag = inputs(fleet,clip,spec)
    result = infer(t,p,clip['optical'],np.asarray(clip['eye']))
    return audit(fleet,clip,t,p,base,shifted,lag,result)


def keys():
    return product(model.RULES,CASES,model.WIDTHS,model.CHANNELS)


def validate(spec,rows):
    coverage,earlier = {},{}
    for (rule,c,width,channel),r in zip(keys(),rows,strict=True):
        if (not 0<=r['valid']<=r['ready']<=45 or type(r['possible'])!=bool
                or r['possible'] and r['valid']<3 or coverage.setdefault(width,r['ready'])!=r['ready']):
            raise ValueError('unexpected support')
        for label in ('first','fixed'):
            a = r[label]
            if a is None:
                continue
            l,h,y = a['low'],a['high'],a['truth']
            if (not 0<=a['time']<9. or not 0<=a['packet']<45 or not all(map(isfinite,(l,h,y))) or l>h
                    or a['valid']!=(a['optical'] and a['sensor'] and a['motion'])
                    or a['valid'] and not l-TOL<=y<=h+TOL or c in ('noisy','delay') and abs(y)>TOL
                    or label=='first' and (a['packet']<2 or l<=0.<=h or a['valid'] and not r['possible'])
                    or label=='fixed' and a['packet']!=FIXED):
                raise ValueError('invalid conditional range or height')
        key = c,width,channel
        old = earlier.get(key)
        if old and (r['valid']<old['valid'] or r['first'] and
                    (not old['first'] or r['first']['packet']<old['first']['packet'])):
            raise ValueError('non-nested timing assumptions')
        earlier[key] = r


def run(source,folder,until):
    plan,jobs = design(source)
    fleet = Fleet()
    return local_replay.run(folder,until,plan,jobs,
        lambda s:evaluate(fleet,verified_clip(source,s['clip']),s),validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.source,a.folder,a.until)
