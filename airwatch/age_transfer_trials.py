"""Independent timing replication with both onset and recovery of state age."""
import argparse
from datetime import datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

import numpy as np

from flight import Fleet
from .freshness_trials import draw,normalize,signature
from .latency_run import exclusive,save
from .matched_age_trials import matched,manifest as prior
from .position_bridge import dispatch
from .pulse_trials import schedule
from .revision_trials import clips,sample
from .velocity_tapes import Capture,history

FIRST,N = 797004,108
CONDITIONS = ('clean','drift','loss','jitter')
SIGNS = ('onset','recovery')


def draws(scene,name,seed):
    rng = np.random.default_rng(int(signature(['age_transfer',name,seed])[:16],16))
    zero = scene[2][0]['t']
    start = zero+rng.uniform(4.5,9.5)
    delay = rng.uniform(.10,.75)
    shift = rng.uniform(3.,11.)+zero
    strength = rng.uniform(.75,3.25)*rng.choice([-1.,1.])
    _,_,source,events,truth = next(schedule(scene,name,seed))
    t = source['pulse']
    phase = rng.uniform(-.08,.08)
    jitter = rng.normal(0.,.09,len(t))
    noise = rng.normal(0.,3.,(len(t),3))
    error = rng.normal(0.,.45,noise.shape)
    for i,dt in enumerate(np.diff(t),1):
        for x,r in ((jitter,.15**dt),(noise,.9**(dt/.2))):
            x[i] = x[i-1]*r+np.sqrt(1.-r*r)*x[i]
    # A side-receiver outage is unrelated to the API or state switches.
    loss_at = zero+rng.uniform(4.,9.)
    partial = [e for e in events if e[1] or not loss_at<=t[e[2]]<loss_at+2.5]
    def state(times):
        position = scene[0]
        v = (position(times+.05)-position(times-.05))/.1
        return dict(pulse=t,point=position(times)+noise,velocity=v+error,axis=normalize(v))
    for case in CONDITIONS:
        actual = t-phase-jitter*(1.8 if case=='jitter' else 1.)
        current = state(actual)
        gain = strength*np.clip((t-shift)/2.,0.,1.) if case=='drift' else np.zeros_like(t)
        bias = gain[:,None]*current['axis']
        for direction in SIGNS:
            stale = (t>=start) if direction=='onset' else (t<start)
            old = state(actual-delay*stale)
            _,arms = matched(current,old,bias)
            arms['control'] = dict(current,velocity=current['velocity']+bias)
            yield case,direction,start,arms,partial if case=='loss' else events,truth


def rows(scene,name,seed):
    cached = {}
    for case,direction,start,arms,events,truth in draws(scene,name,seed):
        if case not in cached:
            selected,_,_,_ = dispatch(scene,events,'key_carry')
            tokens = {i:o.token for _,kind,i,o in events if kind==1}
            seen,unique = set(),{}
            for i,value in selected.items():
                if tokens[i] not in seen:
                    seen.add(tokens[i])
                    unique[i] = value
            cached[case] = unique
        def run(series):
            return sample(scene,series,cached[case],truth,start,0.,case,seed,name,
                          factory=Capture,audit=history)['0']
        if direction=='onset':
            control = run(arms['control'])
        yield dict(seed=seed,name=name,case=case,direction=direction,
                   events=dict(age=run(arms['age']),spatial=run(arms['spatial']),control=control))


def manifest():
    return dict(prior(),age_transfer_trials=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest())


def read(folder):
    if json.loads((folder/'design.json').read_text())!=manifest():
        raise ValueError('different transfer definition')
    for seed in range(FIRST,FIRST+N):
        expected = {(name,c,s) for name in clips('test') for c in CONDITIONS for s in SIGNS}
        for r in json.loads(gzip.decompress((folder/f'{seed}.gz').read_bytes())):
            expected.remove((r['name'],r['case'],r['direction']))
            if r['seed']!=seed or set(r['events'])!={'age','spatial','control'}:
                raise ValueError('missing or unpaired controls')
            yield r
        if expected:
            raise ValueError('incomplete replication')


def run(cache,folder,deadline):
    folder.mkdir(exist_ok=True,parents=True)
    with exclusive(folder):
        design = folder/'design.json'
        if design.exists() and json.loads(design.read_text())!=manifest():
            raise ValueError('definition changed')
        if not design.exists():
            save(design,manifest())
        fleet = Fleet()
        for seed in range(FIRST,FIRST+N):
            path = folder/f'{seed}.gz'
            if path.exists():
                continue
            results = []
            for name in clips('test'):
                if (time.time()>=deadline or (folder/'STOP').exists() or
                        (folder.parent/'STOP').exists() or shutil.disk_usage(folder).free<12*1024**3):
                    return
                results.extend(rows(draw(name,seed,cache,fleet),name,seed))
            tmp = path.with_suffix('.part')
            tmp.write_bytes(gzip.compress(json.dumps(results,allow_nan=False).encode(),mtime=0))
            tmp.replace(path)
            print(seed,flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache',type=Path)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--until',type=datetime.fromisoformat,required=True)
    args = parser.parse_args()
    if args.until.tzinfo is None or not 0<args.until.timestamp()-time.time()<=36000.:
        parser.error('choose a UTC deadline within ten hours')
    run(args.cache,args.folder,args.until.timestamp())
