"""Paired offline tests for two receiver timestamps and one 1 Hz API."""
import argparse
from datetime import datetime
import gzip
import json
from pathlib import Path
import shutil
import time

import numpy as np

from flight import Fleet
from .freshness_trials import draw,signature
from .latency_run import exclusive,save
from .position_join import Observation
from .pulse_trials import schedule,manifest as pulse_manifest
from .revision_trials import clips,sample
from .twin_clock import MODES,dispatch

START,COUNT = 794007,54
CASES = ('normal','queue','clear','renewal_queue','missed_queue','state_age','alias',
         'sparse','slow','offset','echo','outage')


def paired(scene,name,seed):
    rng = np.random.default_rng(int(signature(['second_clock',name,seed])[:16],16))
    n = 56
    loss = rng.random(n)
    skew = rng.uniform(-.025,.025)
    delay = rng.lognormal(np.log(.065),.55,n)+.6*(rng.random(n)<.07)
    transit = rng.lognormal(np.log(.003),.35,n)
    for base,onset,data,events,truth in schedule(scene,name,seed):
        if base not in CASES:
            continue
        stream = [(a,2*k,i,o) for a,k,i,o in events]
        primary = {j:o for _,k,j,o in events if k==0}
        # The merger uses only exact keys. Include every API key plus
        # all A keys so the online pair preference has its full history.
        keys = {truth[i]:o.token for _,k,i,o in events if k==1}
        keys.update({j:o.token for j,o in primary.items()})
        for case in (base,*CASES[7:]) if base=='queue' else (base,):
            both = stream.copy()
            for j,token in keys.items():
                if loss[j]<(.55 if case=='sparse' else .15):
                    continue
                t = float(data['pulse'][j])
                if case=='outage' and 5.<=t-scene[2][0]['t']<=10.:
                    continue
                if case=='echo':
                    if j not in primary:
                        continue
                    t = primary[j].epoch
                offset = -.16 if case=='offset' else skew
                stamp = float(t+transit[j]-.003+offset)
                arrival = float(t+transit[j]+delay[j]+(.8 if case=='slow' else .04))
                both.append((arrival,1,j,Observation(stamp,token=token)))
            yield case,onset,data,sorted(both,key=lambda r:r[:2]),truth


def rows(scene,name,seed):
    for case,onset,data,events,truth in paired(scene,name,seed):
        cache = {}
        for mode in MODES:
            selected,direct = dispatch(scene,events,mode)
            key = tuple(selected.items())
            if key not in cache:
                arms = sample(scene,data,selected,truth,onset,25,case,seed,name)
                cache[key] = {k:None if e is None else
                              [e['early'],e['verified'],e['delay'],e['first']['estimate'],
                               e['updates'][-1]['estimate_m']] for k,e in arms.items()}
            yield dict(seed=seed,case=case,name=name,mode=mode,n=len(selected),direct=direct,
                       arms=cache[key])


def manifest():
    from hashlib import sha256
    return dict(pulse_manifest(),**{m:sha256(Path(__file__).with_name(m+'.py').read_bytes().replace(
        b'\r\n',b'\n')).hexdigest() for m in ('twin_clock','twin_trials')})


def run(cache,folder,deadline):
    folder.mkdir(exist_ok=True,parents=True)
    with exclusive(folder):
        design = folder/'design.json'
        if design.exists() and json.loads(design.read_text())!=manifest():
            raise ValueError('definition changed')
        if not design.exists():
            save(design,manifest())
        fleet = Fleet()
        for seed in range(START,START+COUNT):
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
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    args = p.parse_args()
    if args.until.tzinfo is None or not 0<args.until.timestamp()-time.time()<=36000.:
        p.error('choose a UTC deadline within ten hours')
    run(args.cache,args.folder,args.until.timestamp())
