"""Optical candidates for small shifts under different position clock precision."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

import numpy as np

from flight import Fleet
from .freshness_trials import draw,signature
from .latency_run import exclusive,save
from .revision_trials import clips
from .split_scan_trials import (CASES as LAYOUT,SIGNS,OFFSETS,encode,decode,
                                sample,plan as source)
from .state_stamp_trials import conditions,stamps,prepare

CASES = ('raw','ms50','ms100','rounded','jump','drift','outage')
SIZES = (10.,15.,20.,25.)
SETS = dict(dev=('train',819000,48),test=('test',820008,120))


def design(split,seed):
    _,start,n = SETS[split]
    i = seed-start
    if not 0<=i<n:
        raise ValueError('unknown seed')
    return SIZES[i%4],OFFSETS[(i//4)%3]


def arms(scene,name,seed):
    phase = np.random.default_rng(int(signature(['quantum',seed,name])[:16],16)).uniform(0.,.25)
    for case,switch,data,selected,truth,args in conditions(scene,name,seed):
        if case not in ('onset','drift','outage'):
            continue
        for label in CASES[:5] if case=='onset' else (case,):
            stamp = stamps(*args,label if label in ('ms100','jump','raw') else 'ms50')
            if label=='rounded':
                stamp = phase+.25*np.rint((stamp-phase)/.25)
            series = prepare(data,selected,truth,stamp,False)
            yield label,switch,series,selected,truth


def plan():
    if len(CASES)!=len(LAYOUT):
        raise ValueError('invalid event layout')
    return dict(source(),fine_trials=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest(),contexts=list(CASES))


def read(folder,split):
    if json.loads((folder/'design.json').read_text())!=plan():
        raise ValueError('incompatible trial')
    role,start,n = SETS[split]
    for seed in range(start,start+n):
        batch = iter(decode(folder/f'{seed}.gz',seed,role))
        size,offset = design(split,seed)
        for name in clips(role):
            for case in CASES:
                yield dict(seed=seed,name=name,case=case,size=size,offset=offset,
                           arms={s:next(batch) for s in SIGNS})


def run(cache,folder,deadline):
    folder.mkdir(exist_ok=True,parents=True)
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
                    decode(path,seed,role)
                    continue
                batch = []
                size,offset = design(split,seed)
                for name in clips(role):
                    scene = draw(name,seed,cache,fleet)
                    for expected,fields in zip(CASES,arms(scene,name,seed),strict=True):
                        if stop():
                            return
                        label,switch,data,selected,truth = fields
                        if label!=expected:
                            raise ValueError('wrong timing condition')
                        batch.extend(sample(scene,data,selected,truth,switch+offset,size))
                blob = encode(seed,batch)
                if stop() or total+len(blob)>96*1024**2:
                    return
                tmp = path.with_suffix('.part')
                tmp.write_bytes(blob)
                decode(tmp,seed,role)
                tmp.replace(path)
                total += len(blob)
                print(split,seed,total,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    run(a.cache,a.folder,a.until.timestamp())
