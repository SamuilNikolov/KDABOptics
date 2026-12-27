"""Replay clock, frozen-image and pointing errors before optical association."""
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
from .freshness_trials import draw,signature
from .latency_run import exclusive,save
from .rebound import FEATURES,POLICIES
from .rebound_trials import FIELDS,SIGNS,conditions
from .revision_trials import clips

SETS = dict(dev=('train',829008,48),test=('test',830004,120))
CASES = ('ordinary','sustained','extra','camera_lag','freeze','yaw10','yaw25','drift','combined')


def design(split,seed,name):
    role,start,n = SETS[split]
    if not start<=seed<start+n or name not in clips(role):
        raise ValueError('outside study')
    rng = np.random.default_rng(int(signature(['optical_fault',seed,name])[:16],16))
    return rng.uniform(10.,65.),rng.uniform(-3.,3.),rng.choice([-1.,1.])


def optics(scene,switch,mode,sign):
    """Copy complete simulated frames or rotate all their rays about local up.

    The pipeline sees the original frame clock and delivery schedule. Ground
    truth for scoring follows the actual source observations separately.
    """
    if mode not in ('camera_lag','freeze','yaw10','yaw25') or sign not in (-1,1):
        raise ValueError('unknown camera condition')
    frames,labels = scene[2:4]
    times = np.array([f['t'] for f in frames])
    if not np.all(np.diff(times)>0.):
        raise ValueError('unordered frames')
    anchor_index = max(0,int(np.searchsorted(times,switch))-1)
    angle = np.deg2rad(sign*dict(yaw10=.1,yaw25=.25).get(mode,0.))
    c,s = np.cos(angle),np.sin(angle)
    rotated = np.array([[c,-s,0.],[s,c,0.],[0.,0.,1.]])
    new,truth = [],[]
    for i,f in enumerate(frames):
        j = i
        if f['t']>=switch:
            if mode=='camera_lag':
                j = max(0,int(np.searchsorted(times,f['t']-.40+1.e-7,side='right'))-1)
            elif mode=='freeze' and f['t']<switch+1.5:
                j = anchor_index
        obs = frames[j]['observations']
        if angle and f['t']>=switch:
            obs = [dict(o,ray_enu=(rotated@o['ray_enu']).tolist()) for o in obs]
        new.append(dict(f,observations=obs))
        truth.append(labels[j])
    by_time = {f['t']:f for f in new}
    delivered = [(arrival,by_time[f['t']]) for arrival,f in scene[5]]
    return (*scene[:2],new,truth,scene[4],delivered,*scene[6:])


def older(pos,src,actual,switch):
    """Evaluate the trajectory 450 ms earlier while retaining the noise draw."""
    epoch = actual-.45*(src['pulse']>=switch)
    def velocity(t):
        return (pos(t+.05)-pos(t-.05))/.1
    v = velocity(epoch)
    return dict(src,point=src['point']+(pos(epoch)-pos(actual)),
                velocity=src['velocity']+(v-velocity(actual)),
                axis=v/np.linalg.norm(v,axis=1)[:,None])


def conditions_for(scene,name,seed,sign):
    states = {c:(t,src,keep,lookup,args[1])
              for c,t,src,keep,lookup,args in conditions(scene,name,seed)}
    switch,src,full,lookup,actual = states['onset']
    extra = older(scene[0],src,actual,switch)
    drift = states['drift'][1]
    lag = optics(scene,switch,'camera_lag',sign)
    for case in CASES:
        camera,data,keep = scene,src,full
        if case=='ordinary':
            data = states['baseline'][1]
        elif case=='extra':
            data = extra
        elif case=='drift':
            data = drift
        elif case=='combined':
            camera,keep = lag,states['outage'][2]
            data = dict(extra,velocity=extra['velocity']+(drift['velocity']-src['velocity']))
        elif case=='camera_lag':
            camera = lag
        elif case in ('freeze','yaw10','yaw25'):
            camera = optics(scene,switch,case,sign)
        yield camera,switch,data,keep,lookup


def plan():
    if len(CASES)!=len(anchor.CASES):
        raise ValueError('wrong archive dimensions')
    return dict(anchor.plan(),fault=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest(),faults=list(CASES))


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
                    for camera,switch,src,keep,lookup in conditions_for(scene,name,seed,sign):
                        if stop():
                            return
                        batch.extend(anchor.sample(camera,src,keep,lookup,switch+offset,size,'ordinary'))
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
