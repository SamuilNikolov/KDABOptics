"""Held displacement sizes within and beyond the point model's training range."""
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
from .rebound_trials import FIELDS
from .revision_trials import clips

SETS = dict(test=('test',840000,120))
BANDS = ('small','middle','outside')
MODES = ('raw','clock','both')
CASES = tuple((mode,band) for mode in MODES for band in BANDS)


def design(split,seed,name):
    role,start,n = SETS[split]
    if not start<=seed<start+n or name not in clips(role):
        raise ValueError('outside study')
    rng = np.random.default_rng(int(signature(['aid-range',seed,name])[:16],16))
    sizes = dict(small=rng.uniform(10.,25.),middle=rng.uniform(25.,65.),
                 outside=rng.uniform(65.,120.))
    return sizes,rng.uniform(-3.,3.),rng.choice([-1.,1.])


def conditions_for(scene,name,seed,sign):
    streams = dict(zip(aids.CASES,aids.conditions_for(scene,name,seed,sign),strict=True))
    for mode,band in CASES:
        yield (*streams[mode],band)


def plan():
    if len(CASES)!=len(anchor.CASES):
        raise ValueError('wrong archive dimensions')
    return dict(aids.plan(),size_test=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest(),bands=[list(c) for c in CASES])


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
                    for camera,switch,src,keep,lookup,shape,band in conditions_for(scene,name,seed,sign):
                        if stop():
                            return
                        batch.extend(anchor.sample(camera,src,keep,lookup,switch+offset,size[band],shape))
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
