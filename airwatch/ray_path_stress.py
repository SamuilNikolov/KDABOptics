"""Counterfactual camera and velocity faults for the frozen optical path rules."""
import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np

from flight import Fleet
from .freshness_trials import draw,signature
from .ray_path_eval import aggregate
from .ray_path_model import Models
from .ray_path_trials import move,responses,views,MOVES
from .receiver_results import save
from .receiver_trials import variants,retime
from .sparse_motion import unit

START,COUNT = 779007,27
FAULTS = ('clean','early','late','slow','noise','velocity','surge','mixed','foreign','shared')


def camera_fault(scene,frames,fault):
    """Remap recorded exposure time without making frames available in the future."""
    t0 = scene[2][0]['t']
    deliveries,labels = [],[]
    for i,((arrival,row),truth) in enumerate(zip(frames,scene[3],strict=True)):
        if fault in ('slow','mixed') and i%3:
            continue
        t = row['t']
        # A gradual local timestamp fault. Keep exposures strictly ordered.
        q = max(0.,min(1.,(t-t0-6.)/2.))
        error = q*{'early':-.24,'late':.24,'mixed':.24}.get(fault,0.)
        deliveries.append((arrival+max(error,0.),dict(row,t=t+error)))
        labels.append(truth)
    return (*scene[:2],[frame for _,frame in deliveries],labels,scene[4],deliveries,*scene[6:])


def camera_noise(frames,noise):
    # Same angular error for every track in a frame and every matched arm.
    changed = []
    for (arrival,frame),delta in zip(frames,noise,strict=True):
        obs = []
        for item in frame['observations']:
            ray = np.asarray(item['ray_enu'])+delta
            obs.append(dict(item,ray_enu=(ray/np.linalg.norm(ray)).tolist()))
        changed.append((arrival,dict(frame,observations=obs)))
    return changed


def velocity_fault(data,fault,start,direction):
    if fault not in ('velocity','surge','mixed'):
        return data
    result = {}
    for i,(f,states) in data.items():
        along = unit(f.speed)
        if fault=='velocity':
            error = 2.
        else:
            error = 4. if 0.<=f.t-start<3. else 0.
        speed = tuple(v+direction*error*u for v,u in zip(f.speed,along,strict=True))
        result[i] = replace(f,speed=speed),states
    return result


def challenge(scene,name,seed,faults=FAULTS):
    t0 = scene[2][0]['t']
    rng = np.random.default_rng(int(signature(['path_stress',seed,name])[:16],16))
    noise = rng.normal(0.,np.deg2rad(.025),(len(scene[2]),3))
    for i in range(1,len(noise)):
        noise[i] = .8*noise[i-1]+.6*noise[i]
    direction = rng.choice([-1.,1.])
    onset = t0+rng.uniform(5.,9.)
    inputs = {}
    for case,start,base,truth,events in variants(scene,name,seed,('step','foreign','shared')):
        data,_ = retime(events,'strict',base,truth,t0+16.)
        inputs[case] = start,data
    tape = {}
    for fault in faults:
        if fault not in FAULTS:
            raise ValueError('unknown stress condition')
        start,data = inputs[fault if fault in ('shared','foreign') else 'step']
        packets = velocity_fault(data,fault,onset,direction)
        arms = {}
        for sign in (0,1,-1):
            runs = {}
            for kind in (('original',*MOVES) if sign else ('original',)):
                key = start,sign,kind
                if key not in tape:
                    tape[key] = scene[5] if kind=='original' else move(scene,start,25*sign,kind)
                frames = tape[key]
                if fault in ('noise','mixed'):
                    frames = camera_noise(frames,noise)
                changed = camera_fault(scene,frames,fault)
                runs[kind] = list(responses(changed,packets,start,25*sign,changed[5]))
            motions = {tuple((x['delay'],x['estimate']) for x in rows) for rows in runs.values()}
            if len(motions)!=1:
                raise ValueError('camera intervention changed motion proposals')
            arms[str(sign)] = runs
        yield dict(seed=seed,name=name,case=fault,size=25,role='stress',arms=arms)


def run(cache):
    fleet = Fleet()
    for seed in range(START,START+COUNT):
        for name in views('test'):
            yield from challenge(draw(name,seed,cache,fleet),name,seed)
        print(seed,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('model',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('choose a new output file')
    model = Models.load(a.model)
    save(a.out,aggregate(run(a.cache),model))
