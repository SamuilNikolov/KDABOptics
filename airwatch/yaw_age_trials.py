"""Paired transitions of hidden state age, optical yaw and signed position errors."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

import numpy as np

from flight import Fleet
from . import anchor_trials as anchor
from . import landmark_trials as marks
from . import optical_fault_trials as faults
from .freshness_trials import draw,signature
from .latency_run import exclusive,save
from .rebound import FEATURES,POLICIES
from .rebound_trials import FIELDS,conditions
from .revision_trials import clips

SETS = dict(dev=('train',833004,48),test=('test',834000,120))
CASES = ('stable','age','yaw','coupled','recover','ramp','outage','lag','drift')


def design(split,seed,name):
    role,start,n = SETS[split]
    if not start<=seed<start+n or name not in clips(role):
        raise ValueError('outside study')
    rng = np.random.default_rng(int(signature(['yaw-age',seed,name])[:16],16))
    return rng.uniform(10.,65.),rng.uniform(-3.,3.),rng.choice([-1.,1.])


def rotations(times,start,name,seed,sign):
    rng = np.random.default_rng(int(signature(['rotation',seed,name])[:16],16))
    when = start+rng.uniform(-2.,2.)
    angle = sign*rng.uniform(.05,.25)
    return angle*(times>=when),angle*np.clip((times-when)/3.,0.,1.)


def conditions_for(scene,name,seed,sign):
    bank = {c:(t,src,keep,lookup,args[1])
            for c,t,src,keep,lookup,args in conditions(scene,name,seed)}
    switch,src,full,lookup,actual = bank['onset']
    base = bank['baseline'][1]
    extra = faults.older(scene[0],src,actual,switch)
    drift = bank['drift'][1]
    biased = dict(extra,velocity=extra['velocity']+(drift['velocity']-src['velocity']))
    lag = faults.optics(scene,switch,'camera_lag',sign)
    step,ramp = rotations(np.array([f['t'] for f in scene[2]]),switch,name,seed,sign)
    yaw = marks.rotated(scene,step)
    gradual = marks.rotated(scene,ramp)
    for case in CASES:
        camera,data,keep,shape = yaw,extra,full,'ordinary'
        if case=='stable':
            camera,data = scene,base
        elif case=='age':
            camera = scene
        elif case=='yaw':
            data = base
        elif case=='recover':
            data,shape = bank['recovery'][1],'reverse'
        elif case=='ramp':
            camera,shape = gradual,'grow5'
        elif case=='outage':
            keep = bank['outage'][2]
        elif case=='lag':
            camera = marks.rotated(lag,step)
        elif case=='drift':
            data,shape = biased,'grow2'
        yield camera,switch,data,keep,lookup,shape


def plan():
    if len(CASES)!=len(anchor.CASES):
        raise ValueError('wrong archive dimensions')
    return dict(marks.plan(),yaw_age=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest(),transitions=list(CASES))


def run(cache,folder,deadline):
    folder.mkdir(parents=True,exist_ok=True)
    with exclusive(folder):
        manifest = folder/'design.json'
        if not manifest.exists():
            save(manifest,plan())
        if json.loads(manifest.read_text())!=plan():
            raise ValueError('changed study')
        fleet = Fleet()
        total = sum(p.stat().st_size for p in folder.glob('*.gz'))
        def stop():
            return time.time()>=deadline or (folder/'STOP').exists() or (folder.parent/'STOP').exists()
        for split,(role,start,n) in SETS.items():
            for seed in range(start,start+n):
                if stop() or shutil.disk_usage(folder).free<12*1024**3:
                    return
                path = folder/f'{seed}.gz'
                if path.exists():
                    anchor.unpack(path,seed,role)
                    continue
                batch = []
                for name in clips(role):
                    scene = draw(name,seed,cache,fleet)
                    size,offset,sign = design(split,seed,name)
                    for camera,switch,src,keep,lookup,shape in conditions_for(scene,name,seed,sign):
                        if stop():
                            return
                        batch.extend(anchor.sample(camera,src,keep,lookup,switch+offset,size,shape))
                blob = anchor.encode(seed,batch)
                if stop() or total+len(blob)>160*1024**2:
                    return
                tmp = path.with_suffix('.part')
                tmp.write_bytes(blob)
                anchor.unpack(tmp,seed,role)
                tmp.replace(path)
                total += len(blob)
                print(seed,total,flush=True)


def data(folder,split):
    if json.loads((folder/'design.json').read_text())!=plan():
        raise ValueError('changed study')
    role,start,n = SETS[split]
    parts = [anchor.unpack(folder/f'{i}.gz',i,role) for i in range(start,start+n)]
    ns,rows = (np.concatenate(items) for items in zip(*parts,strict=True))
    k = len(anchor.META)+len(FIELDS)
    x = rows[:,k:].reshape(-1,len(POLICIES),len(FEATURES))
    return rows[:,:len(anchor.META)],rows[:,len(anchor.META):k],x,ns.astype(int)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    run(a.cache,a.folder,a.until.timestamp())
