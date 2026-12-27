"""Matched candidate test with independent receiver and state fault families."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

import numpy as np

from flight import Fleet
from . import distance_trials as state
from . import scan_transfer_trials as receiver
from .freshness_trials import draw,signature
from .latency_run import exclusive,save
from .revision_trials import clips
from .split_scan_trials import SIGNS,sample,encode,decode

FIRST,N = 817008,192
EDGES = (5.,20.,40.,65.,90.)
SOURCES = dict(state=state,receipt=receiver)


def design(seed,name):
    i = seed-FIRST
    if not 0<=i<N:
        raise ValueError('unsupported timing seed')
    rng = np.random.default_rng(int(signature(['followup_size',seed,name])[:16],16))
    family = ('state','receipt')[(i//12)%2]
    m = i%4
    return family,rng.uniform(EDGES[m],EDGES[m+1]),((i//4)%3-1)*rng.uniform(.5,3.)


def plan():
    if len(state.CASES)!=len(receiver.CASES):
        raise ValueError('unequal study designs')
    digest = sha256(Path(__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    return dict(study=digest,state=state.plan(),receipt=receiver.plan())


def read(folder):
    if json.loads((folder/'design.json').read_text())!=plan():
        raise ValueError('different study')
    for seed in range(FIRST,FIRST+N):
        it = iter(decode(folder/f'{seed}.gz',seed,'test'))
        for name in clips('test'):
            family,size,offset = design(seed,name)
            for case in SOURCES[family].CASES:
                yield family,case,size,offset,[next(it) for _ in SIGNS]


def generate(cache,folder,deadline):
    folder.mkdir(exist_ok=True,parents=True)
    with exclusive(folder):
        manifest = folder/'design.json'
        if not manifest.exists():
            save(manifest,plan())
        if json.loads(manifest.read_text())!=plan():
            raise ValueError('inconsistent trial')
        fleet = Fleet()
        total = sum(p.stat().st_size for p in folder.glob('*.gz'))
        def stop():
            return time.time()>=deadline or (folder/'STOP').exists() or (folder.parent/'STOP').exists()
        for seed in range(FIRST,FIRST+N):
            path = folder/f'{seed}.gz'
            if stop() or shutil.disk_usage(folder).free<12*1024**3:
                return
            if path.exists():
                decode(path,seed,'test')
                continue
            batch = []
            for name in clips('test'):
                family,size,offset = design(seed,name)
                generator = SOURCES[family]
                scene = draw(name,seed,cache,fleet)
                for expected,record in zip(generator.CASES,generator.conditions(scene,name,seed),strict=True):
                    if stop():
                        return
                    case,switch,data,selected,truth = record
                    if expected!=case:
                        raise ValueError('misordered study')
                    batch.extend(sample(scene,data,selected,truth,switch+offset,size))
            blob = encode(seed,batch)
            if stop() or total+len(blob)>80*1024**2:
                return
            tmp = path.with_suffix('.part')
            tmp.write_bytes(blob)
            decode(tmp,seed,'test')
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
    generate(a.cache,a.folder,a.until.timestamp())
