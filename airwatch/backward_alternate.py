"""Matched 1.8 and 2.8 s hidden age envelopes on the test trajectories."""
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
from . import backward_trials as paired
from .backward_trials import conditions_for
from .freshness_trials import draw
from .latency_run import exclusive,save
from .rebound import FEATURES,POLICIES
from .rebound_trials import FIELDS
from .revision_trials import clips

SETS = dict(test=paired.SETS['test'])


def original_wide(seed):
    _,start,n = SETS['test']
    if not start<=seed<start+n:
        raise ValueError('outside paired holdout')
    return (seed-start)//4%3==2


def design(split,seed,name):
    if split!='test':
        raise ValueError('held clips only')
    amount,offset,sign,extra = paired.design(split,seed,name)
    factor = 1.7/2.7 if original_wide(seed) else 2.7/1.7
    return amount,offset,sign,.1+(extra-.1)*factor


def plan():
    return dict(paired.plan(),alternate=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest())


def panels(root):
    role,start,n = SETS['test']
    folders = [root/'BackwardAge',root/'BackwardAlternate']
    for path,experiment in zip(folders,(paired.plan(),plan()),strict=True):
        if json.loads((path/'design.json').read_text())!=experiment:
            raise ValueError('changed holdout')
    for wide in (False,True):
        parts = []
        for i in range(start,start+n):
            folder = folders[int(original_wide(i)!=wide)]
            parts.append(anchor.unpack(folder/f'{i}.gz',i,role))
        ns,rows = (np.concatenate(items) for items in zip(*parts,strict=True))
        k = len(anchor.META)+len(FIELDS)
        x = rows[:,k:].reshape(-1,len(POLICIES),len(FEATURES))
        yield rows[:,:len(anchor.META)],rows[:,len(anchor.META):k],x,ns.astype(int)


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


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    run(a.cache,a.folder,a.until.timestamp())
