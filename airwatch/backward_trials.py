"""Test whether backward discrepancies survive longer hidden lag and variable queueing."""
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

from . import untimed_trials as parent

from . import api_hidden_trials as base

SETS = dict(dev=('train',864000,72),test=('test',865008,120))
CASES = ('step','old','clear','gradual','wandering','burst','independent','outage','queue')


def design(split,seed,name):
    role,start,n = SETS[split]
    if not start<=seed<start+n or name not in clips(role):
        raise ValueError('outside study')
    rng = np.random.default_rng(int(signature(['backward',seed,name])[:16],16))
    lo,hi = base.SIZES[(seed-start)%4]
    cap = 1.8 if split=='dev' or (seed-start)//4%3!=2 else 2.8
    return rng.uniform(lo,hi),rng.uniform(-3.,3.),rng.choice([-1.,1.]),rng.uniform(.1,cap)


def profiles(t,rng):
    step = (t>=0.).astype(float)
    duration = rng.uniform(.75,5.)
    ramp = np.clip(t/rng.uniform(1.,5.),0.,1.)
    # A bounded, correlated processing backlog with occasional recoveries.
    walk = np.empty_like(step)
    level = rng.uniform()
    for i,z in enumerate(rng.normal(0.,.18,len(t))):
        level = float(np.clip(level+z,0.,1.))
        walk[i] = level
    return dict(step=step,old=np.ones_like(step),clear=1.-step,gradual=ramp,
                wandering=walk,burst=step*(t<duration),independent=step,
                outage=step,queue=.5*step)


def conditions_for(scene,name,seed,sign,extra):
    bank = {c:(s,src,args) for c,s,src,_,_,args in conditions(scene,name,seed)}
    switch,original,args = bank['baseline']
    pulse,normal = args[:2]
    bias = bank['drift'][1]['velocity']-bank['onset'][1]['velocity']
    _,corrected,_,_ = aids.references(
        np.array([f['t'] for f in scene[2]]),switch,name,seed,sign)
    calibrated = aids.marks.rotated(scene,corrected)
    rng = np.random.default_rng(int(signature(['backlog',seed,name])[:16],16))
    shapes = profiles(pulse-switch,rng)
    for case in CASES:
        src = parent.perturb(scene[0],original,normal,extra*shapes[case],
                             bias*2. if case=='outage' else bias,case=='independent')
        policy = {'outage':'burst','queue':'queue'}.get(case,'state')
        keep,lookup = base.snapshots(scene,src,switch,.5*extra,policy)
        yield calibrated,switch,src,keep,lookup,'ordinary'


def plan():
    return dict(base.plan(),backward=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest(),backward_cases=list(CASES))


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
                    size,offset,sign,extra = design(split,seed,name)
                    for camera,switch,src,keep,lookup,shape in conditions_for(scene,name,seed,sign,extra):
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
