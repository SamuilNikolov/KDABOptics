"""Cross API and receiver epochs with hidden age profiles on identical trajectories."""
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

SETS = dict(test=('test',861000,120))
PATTERNS = ('late','recover','brief')
SOURCES = ('rounded','pulse','receiver')
CASES = tuple((source,pattern) for source in SOURCES for pattern in PATTERNS)


def design(split,seed,name):
    role,start,n = SETS[split]
    if not start<=seed<start+n or name not in clips(role):
        raise ValueError('outside study')
    rng = np.random.default_rng(int(signature(['interface-cross',seed,name])[:16],16))
    lo,hi = base.SIZES[(seed-start)%4]
    return rng.uniform(lo,hi),rng.uniform(-3.,3.),rng.choice([-1.,1.]),rng.uniform(.1,1.8)


def conditions_for(scene,name,seed,sign,extra):
    bank = {c:(s,src,keep,lookup,args)
            for c,s,src,keep,lookup,args in conditions(scene,name,seed)}
    switch,original,_,lookup,args = bank['baseline']
    pulse,normal = args[:2]
    bias = bank['drift'][1]['velocity']-bank['onset'][1]['velocity']
    _,corrected,_,_ = aids.references(
        np.array([f['t'] for f in scene[2]]),switch,name,seed,sign)
    calibrated = aids.marks.rotated(scene,corrected)
    shapes = parent.profiles(pulse-switch)
    feeds = {k:parent.perturb(scene[0],original,normal,extra*shapes[k],bias,False)
             for k in PATTERNS}
    rounded,ref = base.snapshots(scene,original,switch,extra,'state')
    exact = {i:(float(pulse[ref[i]]),arrival) for i,(_,arrival) in rounded.items()}
    for source,pattern in CASES:
        if source=='receiver':
            keep,mapping = bank['outage'][2],lookup
        else:
            keep,mapping = (rounded if source=='rounded' else exact),ref
        yield calibrated,switch,feeds[pattern],keep,mapping,'ordinary'


def plan():
    return dict(base.plan(),cross=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest(),cross_cases=[list(x) for x in CASES])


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
