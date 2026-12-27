"""Simultaneous state ageing, changing speed error and true spatial shifts."""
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
from .age_transfer_trials import CONDITIONS,SIGNS,draws,manifest as source
from .freshness_trials import draw,signature
from .latency_run import exclusive,save
from .position_bridge import dispatch
from .revision_trials import clips,sample
from .velocity_tapes import Capture,history

SETS = dict(fit=('train',801000,60),tune=('train',802008,36),test=('test',803004,120))
SIZES = (15.,25.,40.,60.)
OFFSETS = (-2.,0.,2.)
MODES = ('position','velocity','both')
BUDGET = 256*1024**2


def design(split,seed,name):
    _,first,n = SETS[split]
    i = seed-first
    if not 0<=i<n:
        raise ValueError('invalid timing seed')
    if split=='test':
        return SIZES[i%4],OFFSETS[(i//4)%3]
    rng = np.random.default_rng(int(signature(['joint_fault',seed,name])[:16],16))
    return float(rng.uniform(10.,65.)),float(rng.choice(OFFSETS))


def channels(arms):
    # Shift each arm along the same current tangent. This axis is consumed
    # only by the simulator. A detector sees positions and reported velocity.
    current,old = arms['control'],arms['age']
    return dict(fresh=current,position=dict(current,point=old['point']),
                velocity=dict(current,velocity=old['velocity']),
                both=dict(current,point=old['point'],velocity=old['velocity']))


def release(scene,events):
    selected,_,_,_ = dispatch(scene,events,'key_carry')
    tokens = {i:o.token for _,kind,i,o in events if kind==1}
    seen,unique = set(),{}
    for i,value in selected.items():
        if tokens[i] not in seen:
            seen.add(tokens[i])
            unique[i] = value
    return unique


def rows(scene,name,seed,split):
    size,offset = design(split,seed,name)
    for case,direction,switch,arms,events,truth in draws(scene,name,seed):
        if split!='test' and case not in ('clean','drift'):
            continue
        onset = switch+offset
        selected = release(scene,events)
        for mode,data in channels(arms).items():
            if mode=='fresh' and direction!='onset':
                continue
            control = arms['control']
            i = int(np.searchsorted(data['pulse'],switch))
            miss = np.sum((data['point']-control['point'])*control['axis'],axis=1)
            effect = float(miss[i]-miss[i-1])
            observed = sample(scene,data,selected,truth,onset,size,case,seed,name,
                              factory=Capture,audit=history)
            yield dict(seed=seed,name=name,case=case,channel=mode,
                       direction='none' if mode=='fresh' else direction,
                       size=size,offset=offset,age_step_m=effect,arms=observed)


def plan():
    digest = sha256(Path(__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    return dict(source(),joint_fault_trials=digest)


def read(folder,split):
    if json.loads((folder/'design.json').read_text())!=plan():
        raise ValueError('changed study definition')
    role,start,count = SETS[split]
    cases = CONDITIONS if split=='test' else ('clean','drift')
    channels = [('fresh','none')]+[(m,d) for m in MODES for d in SIGNS]
    for seed in range(start,start+count):
        expected = {(n,c,m,d) for n in clips(role) for c in cases for m,d in channels}
        for r in json.loads(gzip.decompress((folder/f'{seed}.gz').read_bytes())):
            expected.remove((r['name'],r['case'],r['channel'],r['direction']))
            if (r['seed']!=seed or set(r['arms'])!={'0','1','-1'}
                    or (r['size'],r['offset'])!=design(split,seed,r['name'])):
                raise ValueError('invalid timing or arms')
            yield r
        if expected:
            raise ValueError('incomplete joint study')


def run(cache,folder,deadline):
    folder.mkdir(exist_ok=True,parents=True)
    with exclusive(folder):
        manifest = folder/'design.json'
        if manifest.exists() and json.loads(manifest.read_text())!=plan():
            raise ValueError('changed study definition')
        if not manifest.exists():
            save(manifest,plan())
        fleet = Fleet()
        size = sum(p.stat().st_size for p in folder.glob('*.gz'))
        def stopped():
            return (time.time()>=deadline or (folder/'STOP').exists() or (folder.parent/'STOP').exists()
                    or shutil.disk_usage(folder).free<12*1024**3)
        for split,(role,first,n) in SETS.items():
            for seed in range(first,first+n):
                path = folder/f'{seed}.gz'
                if path.exists():
                    continue
                batch = []
                for name in clips(role):
                    if stopped():
                        return
                    batch.extend(rows(draw(name,seed,cache,fleet),name,seed,split))
                data = gzip.compress(json.dumps(batch,allow_nan=False).encode(),compresslevel=3,mtime=0)
                if stopped() or size+len(data)>BUDGET:
                    return
                tmp = path.with_suffix('.part')
                tmp.write_bytes(data)
                tmp.replace(path)
                size += len(data)
                print(split,seed,size,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('choose a UTC deadline within ten hours')
    run(a.cache,a.folder,a.until.timestamp())
