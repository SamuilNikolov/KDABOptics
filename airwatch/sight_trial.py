"""Cold, unassigned optical checks with an audit of every assumption on synthetic images."""
import argparse
from dataclasses import asdict
from datetime import datetime
from itertools import product
from math import isfinite
from pathlib import Path

import numpy as np

from flight import Fleet
from . import gate_camera as camera,local_replay
from .pass_protocol import fingerprint_file
from .reserve_protocol import PROJECT,identifier
from .sight_envelope import RULES,MAX_AGE,limits,triples
from .step_replay import verified_clip

CASES = camera.base.prior.CASES
INDEX = 20   # 4.04 s after measurement onset, fixed before any outcome
TOL = 1.e-6
N = 45


def design(source):
    prior,_ = camera.base.design(source)
    jobs = [dict(clip=c,seed=i,profile=p) for i,c,p in product(range(12),sorted(prior['clips']),camera.PROFILES)]
    files = dict(prior['code'])
    for name in ('sight_envelope','sight_trial','gate_camera','stress_noise','pass_measurements'):
        path = 'airwatch/'+name+'.py'
        files[path] = fingerprint_file(PROJECT/path)
    files['docs/SIGHT_ENVELOPE.md'] = fingerprint_file(PROJECT/'docs/SIGHT_ENVELOPE.md')
    return dict(experiment='sight906',split='development',clips=prior['clips'],code=files,
                profiles=list(camera.PROFILES),cases=list(CASES),tasks=identifier(jobs),
                rules={k:asdict(v) for k,v in RULES.items()},fixed=INDEX),jobs


def observations(frames,eye,t):
    times = np.asarray([a['t'] for a in frames])
    idx = np.searchsorted(times,t)
    if np.any(np.diff(times)<=0.) or np.any(idx>=len(times)) or np.any(times[idx]-t>MAX_AGE):
        raise ValueError('unsupported camera clock')
    counts = [len(frames[j]['observations']) for j in idx]
    rays = np.zeros((len(t),max(1,max(counts)),3))
    mask = np.zeros(rays.shape[:2],bool)
    for i,j in enumerate(idx):
        for k,o in enumerate(frames[j]['observations']):
            if not np.array_equal(o['eye_enu'],eye):
                raise ValueError('moving camera')
            rays[i,k] = o['ray_enu']
            mask[i,k] = True
    return idx,times[idx],rays,mask


def compare(frames,eye,t,reports):
    idx,exposure,rays,mask = observations(frames,eye,t)
    bounds = limits(reports-eye,rays,mask,exposure-t)
    candidates = mask.sum(axis=1)
    actions = {}
    for k,(lo,hi) in bounds.items():
        detected = triples(t,lo>0.)
        j = np.where(detected.any(axis=1),detected.argmax(axis=1),-1)
        actions[k] = j,lo,hi
    return idx,exposure,candidates,actions


def audit(fleet,clip,state,reports,delta,comparison):
    # Only this scoring stage sees the correspondence, true path and interventions.
    idx,exposure,candidates,actions = comparison
    elapsed,t,pos,delayed = (v[-N:] for v in state[:4])
    if elapsed[0]<camera.base.ONSET or elapsed[0]>camera.base.ONSET+.1:
        raise ValueError('different start')
    origin = clip['optical'][0]['t']+camera.base.ONSET
    frame_position = fleet.at(exposure)[clip['actor']][:,:3]
    sight = frame_position-np.asarray(clip['eye'])
    sight /= np.linalg.norm(sight,axis=1,keepdims=True)
    angle = np.full(N,np.inf)
    for i,j in enumerate(idx):
        for o,label in zip(clip['optical'][j]['observations'],clip['targets'][j],strict=True):
            if label==clip['actor']:
                ray = np.array(o['ray_enu'])
                dist = np.degrees(np.arctan2(np.linalg.norm(np.cross(ray,sight[i])),ray@sight[i]))
                angle[i] = min(angle[i],dist)
    base = np.stack([delayed if k in ('mixed','delay') else pos for k in CASES])
    spatial = delta-(base-pos)
    target = np.linalg.norm(np.cross(spatial,sight),axis=2)
    noise = np.linalg.norm(reports-base-spatial,axis=2)
    moved = np.linalg.norm(base-frame_position,axis=2)
    ready = candidates>0
    rows = {}
    for k,(first,lo,hi) in actions.items():
        rule = RULES[k]
        optical = angle<=rule.angle_deg
        position = noise<=rule.position_m
        motion = moved<=rule.speed_mps*(exposure-t+rule.clock_s)+TOL
        valid = optical&position&motion
        covered = (target>=lo-TOL)&(target<=hi+TOL)
        if np.any(valid&~covered):
            raise ValueError('conditional interval failed within assumptions')
        common = triples(t,valid)
        def snapshot(i,j,span):
            if j<0 or not ready[j]:
                return None
            sub = slice(j-span+1,j+1)
            return dict(packet=int(j),time=float(exposure[j]-origin),count=int(candidates[j]),
                        low=float(lo[i,j]),high=float(hi[i,j]),target=float(target[i,j]),
                        present=bool(np.isfinite(angle[sub]).all()),optical=bool(optical[sub].all()),
                        position=bool(position[i,sub].all()),motion=bool(motion[i,sub].all()),
                        valid=bool(valid[i,sub].all()),covered=bool(covered[i,j]))
        rows[k] = {}
        for i,c in enumerate(CASES):
            rows[k][c] = dict(ready=int(ready.sum()),valid=int(valid[i].sum()),
                              possible=bool(common[i].any()),first=snapshot(i,first[i],3),
                              fixed=snapshot(i,INDEX,1))
    return rows


def evaluate(fleet,clip,spec):
    state = camera.measurements(fleet,clip,spec)
    trials = [camera.base.prior.reports(state,c,(-1)**spec['seed']) for c in CASES]
    reports = np.stack([feed.points['A'][-N:] for feed,_ in trials])
    delta = np.stack([d[-N:] for _,d in trials])
    observations = compare(clip['optical'],np.asarray(clip['eye']),state[1][-N:],reports)
    return audit(fleet,clip,state,reports,delta,observations)


def validate(spec,rows):
    if set(rows)!=set(RULES):
        raise ValueError('different assumptions')
    for name,group in rows.items():
        if set(group)!=set(CASES):
            raise ValueError('different cases')
        for c,r in group.items():
            if (not 0<=r['valid']<=r['ready']<=N or r['ready']!=rows['clock']['noisy']['ready']
                    or type(r['possible'])!=bool or r['possible'] and r['valid']<3):
                raise ValueError('invalid visibility')
            for key in ('first','fixed'):
                a = r[key]
                if a is None:
                    continue
                inside = a['low']-TOL<=a['target']<=a['high']+TOL
                if (not 0<=a['packet']<N or not 0.<=a['time']<9. or not a['count']>0
                        or not 0.<=a['low']<=a['high'] or not isfinite(a['high'])
                        or not 0.<=a['target']<=501.
                        or a['optical'] and not a['present']
                        or a['valid']!=(a['optical'] and a['position'] and a['motion'])
                        or a['covered']!=inside or a['valid'] and not inside
                        or key=='fixed' and a['packet']!=INDEX
                        or key=='first' and (a['packet']<2 or a['low']<=0. or a['valid'] and not r['possible'])):
                    raise ValueError('inconsistent interval')
            fixed = r['fixed']
            for b in ('clock','wide_synchronized') if name=='wide' else ('synchronized',):
                tight = rows[b][c]
                x = tight['fixed']
                if (r['valid']<tight['valid'] or tight['possible'] and not r['possible']
                        or (fixed is None)!=(x is None)
                        or fixed and (fixed['low']>x['low']+TOL or fixed['high']<x['high']-TOL)
                        or r['first'] and (not tight['first'] or r['first']['time']<tight['first']['time'])):
                    raise ValueError('nested allowance mismatch')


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
