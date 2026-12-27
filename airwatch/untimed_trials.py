"""Optical 1 Hz replays with no position clock and unknown age changes."""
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
from . import aid_trials as aids
from .freshness_trials import draw,signature
from .latency_run import exclusive,save
from .rebound import FEATURES,POLICIES
from .rebound_trials import FIELDS,conditions
from .revision_trials import clips

SETS = dict(dev=('train',841008,48),test=('test',842004,120))
CASES = ('ordinary','late','recover','old','ramp','brief','repeat','separate','yaw')


def design(split,seed,name):
    role,start,n = SETS[split]
    if not start<=seed<start+n or name not in clips(role):
        raise ValueError('outside study')
    rng = np.random.default_rng(int(signature(['untimed',seed,name])[:16],16))
    return rng.uniform(10.,120.),rng.uniform(-3.,3.),rng.choice([-1.,1.])


def profiles(elapsed):
    step = (elapsed>=0.).astype(float)
    return dict(ordinary=0.*step,late=step,recover=1.-step,old=np.ones_like(step),
                ramp=np.clip(elapsed/4.,0.,1.),brief=step*(elapsed<2.5),
                repeat=step*((elapsed%3.)<1.5),separate=step,yaw=step)


def perturb(pos,base,normal,extra,bias,separate):
    """Change latent epochs while retaining exactly the same observation noise."""
    def velocity(t):
        return (pos(t+.05)-pos(t-.05))/.1
    age = normal-extra
    v = velocity(age)
    observed = base['velocity']+bias
    if not separate:
        observed = observed+(v-velocity(normal))
    return dict(base,point=base['point']+(pos(age)-pos(normal)),velocity=observed,
                axis=v/np.linalg.norm(v,axis=1)[:,None])


def conditions_for(scene,name,seed,sign):
    bank = {c:(t,src,keep,lookup,args)
            for c,t,src,keep,lookup,args in conditions(scene,name,seed)}
    switch,base,_,lookup,args = bank['baseline']
    pulse,normal = args[:2]
    age = bank['onset'][4][1]
    # The generator draws a constant extra age after the transition.
    delta = np.max(normal-age)+.45
    if not .549999<=delta<=1.200001:
        raise ValueError('unexpected age')
    keep = bank['outage'][2]
    bias = bank['drift'][1]['velocity']-bank['onset'][1]['velocity']
    step,corrected,_,_ = aids.references(
        np.array([f['t'] for f in scene[2]]),switch,name,seed,sign)
    calibrated = aids.marks.rotated(scene,corrected)
    raw = aids.marks.rotated(scene,step)
    delays = profiles(pulse-switch)
    for case in CASES:
        data = perturb(scene[0],base,normal,delta*delays[case],bias,case=='separate')
        camera = raw if case=='yaw' else calibrated
        yield camera,switch,data,keep,lookup,'ordinary'


def plan():
    if len(CASES)!=len(anchor.CASES):
        raise ValueError('wrong archive dimensions')
    return dict(aids.plan(),untimed=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest(),changes=list(CASES))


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
