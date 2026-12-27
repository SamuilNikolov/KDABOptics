"""Independent transfer of frozen split screens to receiver and state faults."""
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
from .joint_fault_trials import release
from .latency_run import exclusive,save
from .pulse_trials import schedule,OFFSETS as PULSE_OFFSETS
from .revision_trials import clips
from .split_scan_trials import (CASES as LAYOUT,SIZES,OFFSETS,SIGNS,encode,decode,
                                sample,plan as source)

CASES = ('normal','drift','queue','queue_drift','wander_queue','missed_queue','state_age')
FIRST,N = 809004,144


def design(seed):
    i = seed-FIRST
    if not 0<=i<N:
        raise ValueError('unsupported transfer seed')
    return SIZES[i%4],OFFSETS[(i//4)%3]


def conditions(scene,name,seed):
    rng = np.random.default_rng(int(signature(['transfer_screen',seed,name])[:16],16))
    ramp = scene[2][0]['t']+rng.uniform(3.,11.)
    amount = rng.uniform(.75,3.25)*rng.choice((-1.,1.))
    for case,onset,data,events,truth in schedule(scene,name,seed):
        if case not in CASES:
            continue
        switch = onset-PULSE_OFFSETS[(seed//3)%3]
        selected = release(scene,events)
        yield case,switch,data,selected,truth
        if case in ('normal','queue'):
            delta = amount*np.clip((data['pulse']-ramp)/2.,0.,1.)
            revised = dict(data,velocity=data['velocity']+delta[:,None]*data['axis'])
            yield ('drift' if case=='normal' else 'queue_drift'),switch,revised,selected,truth


def plan():
    if len(CASES)!=len(LAYOUT):
        raise ValueError('incompatible archive layout')
    return dict(source(),scan_transfer_trials=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest(),cases=list(CASES))


def read(folder):
    if json.loads((folder/'design.json').read_text())!=plan():
        raise ValueError('different transfer study')
    for seed in range(FIRST,FIRST+N):
        batch = iter(decode(folder/f'{seed}.gz',seed,'test'))
        size,offset = design(seed)
        for name in clips('test'):
            for case in CASES:
                yield dict(seed=seed,name=name,case=case,size=size,offset=offset,
                           arms={s:next(batch) for s in SIGNS})


def run(cache,folder,deadline):
    folder.mkdir(exist_ok=True,parents=True)
    with exclusive(folder):
        manifest = folder/'design.json'
        if manifest.exists() and json.loads(manifest.read_text())!=plan():
            raise ValueError('changed study')
        if not manifest.exists():
            save(manifest,plan())
        fleet = Fleet()
        total = sum(p.stat().st_size for p in folder.glob('*.gz'))
        def stop():
            return time.time()>=deadline or (folder/'STOP').exists() or (folder.parent/'STOP').exists()
        for seed in range(FIRST,FIRST+N):
            if stop() or shutil.disk_usage(folder).free<12*1024**3:
                return
            path = folder/f'{seed}.gz'
            if path.exists():
                decode(path,seed,'test')
                continue
            size,offset = design(seed)
            batch = []
            for name in clips('test'):
                scene = draw(name,seed,cache,fleet)
                for expected,fields in zip(CASES,conditions(scene,name,seed),strict=True):
                    case,switch,data,selected,truth = fields
                    if stop():
                        return
                    if case!=expected:
                        raise ValueError('unexpected case order')
                    batch.extend(sample(scene,data,selected,truth,switch+offset,size))
            blob = encode(seed,batch)
            if stop() or total+len(blob)>96*1024**2:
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
        p.error('deadline must be within ten hours')
    run(a.cache,a.folder,a.until.timestamp())
