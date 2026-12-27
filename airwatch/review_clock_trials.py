"""Hold position age fixed and change only the velocity sampling clock."""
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
from . import bridge_size_trials as base
from .freshness_trials import draw,signature
from .latency_run import exclusive,save
from .rebound import FEATURES,POLICIES
from .rebound_trials import FIELDS
from .revision_trials import clips

from . import bridge_range_trials as broad

SETS = dict(together=('test',877008,120),separate=('test',877008,120))
CASES = base.CASES


def design(split,seed,name):
    role,start,n = SETS[split]
    if not start<=seed<start+n or name not in clips(role):
        raise ValueError('outside velocity timing study')
    rng = np.random.default_rng(int(signature(['review-clock',seed,name])[:16],16))
    lo,hi = broad.BINS[(seed-start)%4]
    return rng.uniform(lo,hi),rng.choice([-1.,1.]),rng.uniform(.1,4.8)


def conditions(split,scene,name,seed,sign,extra):
    baseline = {k:src for k,_,src,_,_,_ in base.conditions(scene,name,seed)}
    bias = baseline['drift']['velocity']-baseline['onset']['velocity']
    for case,row in zip(CASES,base.conditions_for(scene,name,seed,sign,extra),strict=True):
        camera,onset,src,keep,lookup,shape = row
        if split=='separate':
            # Preserve velocity bias and noise. Position, axis, optical frames,
            # retained snapshot IDs and delivery schedule are held fixed.
            velocity = baseline['baseline']['velocity']+bias*(2. if case=='outage' else 1.)
            src = dict(src,velocity=velocity)
        yield camera,onset,src,keep,lookup,shape


def plan(split):
    return dict(broad.plan(split),clock_source=sha256(
        Path(__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest(),
        velocity_clock=split)


def directory(root,split):
    if split not in SETS:
        raise ValueError('unknown velocity clock')
    return root/('ReviewClock'+split.capitalize())


def run(cache,root,split,deadline):
    folder = directory(root,split)
    folder.mkdir(parents=True,exist_ok=True)
    with exclusive(folder):
        manifest = folder/'design.json'
        if not manifest.exists():
            save(manifest,plan(split))
        if json.loads(manifest.read_text())!=plan(split):
            raise ValueError('changed study')
        fleet = Fleet()
        total = sum(p.stat().st_size for p in folder.glob('*.gz'))
        def stop():
            return time.time()>=deadline or (folder/'STOP').exists() or (folder.parent/'STOP').exists()
        role,start,n = SETS[split]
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
                size,sign,extra = design(split,seed,name)
                for camera,switch,src,keep,lookup,shape in conditions(split,scene,name,seed,sign,extra):
                    if stop():
                        return
                    batch.extend(anchor.sample(camera,src,keep,lookup,switch,size,shape))
            blob = anchor.encode(seed,batch)
            if stop() or total+len(blob)>160*1024**2:
                return
            tmp = path.with_suffix('.part')
            tmp.write_bytes(blob)
            anchor.unpack(tmp,seed,role)
            tmp.replace(path)
            total += len(blob)
            print(seed,total,flush=True)


def data(root,split):
    folder = directory(root,split)
    if json.loads((folder/'design.json').read_text())!=plan(split):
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
    p.add_argument('root',type=Path)
    p.add_argument('split',choices=SETS)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    run(a.cache,a.root,a.split,a.until.timestamp())
