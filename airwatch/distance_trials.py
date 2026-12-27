"""Fresh variable displacements and unobserved state-age changes at 1 Hz."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

import numpy as np

from flight import Fleet
from .freshness_trials import draw,normalize,signature
from .joint_fault_trials import release
from .latency_run import exclusive,save
from .pulse_trials import schedule
from .revision_trials import clips
from .split_scan_trials import (CASES as LAYOUT,SIGNS,encode,decode,
                                sample,plan as source)

CASES = ('normal','onset','recovery','drift','ramp','combined','extreme')
FIRST,N = 816000,144
EDGES = (8.,20.,35.,50.,75.)


def design(seed,name):
    i = seed-FIRST
    if not 0<=i<N:
        raise ValueError('unsupported seed')
    rng = np.random.default_rng(int(signature(['distance_size',seed,name])[:16],16))
    m = i%4
    size = rng.uniform(EDGES[m],EDGES[m+1])
    offset = ((i//4)%3-1)*rng.uniform(.5,3.)
    return float(size),float(offset)


def conditions(scene,name,seed):
    rng = np.random.default_rng(int(signature(['distance_age',seed,name])[:16],16))
    start = scene[2][0]['t']
    pos = scene[0]
    change = start+rng.uniform(5.,9.)
    step = rng.uniform(.10,.75)
    beyond = rng.uniform(.80,1.30)
    rise = rng.uniform(1.,4.)
    bias = rng.uniform(.75,3.25)*rng.choice((-1.,1.))
    ramp = start+rng.uniform(3.,11.)
    _,_,source,events,truth = next(schedule(scene,name,seed))
    t = source['pulse']
    phase = rng.uniform(-.08,.08)
    jitter = rng.normal(0.,.09,len(t))
    noise = rng.normal(0.,3.,(len(t),3))
    dv = rng.normal(0.,.45,noise.shape)
    for i,dt in enumerate(np.diff(t),1):
        for x,r in ((jitter,.15**dt),(noise,.9**(dt/.2))):
            x[i] = r*x[i-1]+np.sqrt(1.-r*r)*x[i]
    outage = start+rng.uniform(4.,9.)
    selected = release(scene,events)
    limited = release(scene,[e for e in events if e[1] or not outage<=t[e[2]]<outage+2.5])
    for case in CASES:
        hidden = step*(t>=change)
        if case=='normal':
            hidden = 0.
        elif case=='recovery':
            hidden = step*(t<change)
        elif case=='ramp':
            hidden = step*np.clip((t-change)/rise,0.,1.)
        elif case=='extreme':
            hidden = beyond*(t>=change)
        error = jitter*(1.8 if case=='combined' else 1.)
        actual = t-np.clip(.25+phase+error,.001,.60)-hidden
        v = (pos(actual+.05)-pos(actual-.05))/.1
        axis = normalize(v)
        if case in ('drift','combined'):
            v += axis*(bias*np.clip((t-ramp)/2.,0.,1.))[:,None]
        state = dict(point=pos(actual)+noise,pulse=t,axis=axis,velocity=v+dv)
        yield case,change,state,(limited if case=='combined' else selected),truth


def plan():
    if len(CASES)!=len(LAYOUT):
        raise ValueError('incompatible archive layout')
    return dict(source(),distance_trials=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest(),cases=list(CASES))


def read(folder):
    if json.loads((folder/'design.json').read_text())!=plan():
        raise ValueError('different transfer study')
    for seed in range(FIRST,FIRST+N):
        batch = iter(decode(folder/f'{seed}.gz',seed,'test'))
        for name in clips('test'):
            size,offset = design(seed,name)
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
            batch = []
            for name in clips('test'):
                size,offset = design(seed,name)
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
