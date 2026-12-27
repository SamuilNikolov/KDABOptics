"""Independent continuous-shift test for the hidden timing screens."""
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
from .freshness_trials import draw,signature
from .latency_run import exclusive,save
from .rebound_cache import compress,unpack,schema
from .rebound_trials import (CASES as ORIGINAL,META,SIGNS,clips,conditions,
                             sample,scenarios,splice)
from .rebound import POLICIES,FEATURES

CASES = ('ordinary','temporary','drift','outage','ramp','jitter','repeat','sustained','recovery')
FIRST,N = 823008,120
LIMIT = 64*1024**2


def design(seed,name):
    if not FIRST<=seed<FIRST+N or name not in clips('test'):
        raise ValueError('invalid test partition')
    rng = np.random.default_rng(int(signature(['continuous_shift',seed,name])[:16],16))
    return rng.uniform(10.,65.),rng.uniform(-3.,3.)


def age_ramp(pos,data,normal,actual,t0):
    """Ease the additional state age in over two seconds, preserving noise."""
    pulse = data['pulse']
    epoch = normal+(actual-normal)*np.clip((pulse-t0)/2.,0.,1.)
    def velocity(t):
        return (pos(t+.05)-pos(t-.05))/.1
    v = velocity(epoch)
    return dict(point=data['point']+(pos(epoch)-pos(normal)),
                velocity=data['velocity']+(v-velocity(normal)),
                axis=v/np.linalg.norm(v,axis=1)[:,None],pulse=pulse)


def challenge(scene,name,seed):
    values = {label:(switch,data,selected,truth)
              for label,switch,data,selected,truth in scenarios(scene,name,seed)}
    switch,base,selected,truth = values['ordinary']
    epochs = {c:args[1] for c,_,_,_,_,args in conditions(scene,name,seed)}
    ramp = age_ramp(scene[0],base,epochs['baseline'],epochs['onset'],switch)
    elapsed = base['pulse']-switch
    older = ((elapsed>=0.)&(elapsed<1.5))|((elapsed>=3.)&(elapsed<4.5))
    repeat = splice(base,values['sustained'][1],older)
    values.update(ramp=(switch,ramp,selected,truth),repeat=(switch,repeat,selected,truth))
    for c in CASES:
        yield values[c]


def plan():
    if len(CASES)!=len(ORIGINAL):
        raise ValueError('unexpected cache layout')
    return dict(schema(),transfer=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest(),cases=list(CASES))


def run(cache,folder,deadline):
    folder.mkdir(parents=True,exist_ok=True)
    with exclusive(folder):
        manifest = folder/'design.json'
        if not manifest.exists():
            save(manifest,plan())
        if json.loads(manifest.read_text())!=plan():
            raise ValueError('different experiment')
        fleet = Fleet()
        total = sum(p.stat().st_size for p in folder.glob('*.gz'))
        def stop():
            return time.time()>=deadline or (folder/'STOP').exists() or (folder.parent/'STOP').exists()
        for seed in range(FIRST,FIRST+N):
            if stop() or shutil.disk_usage(folder).free<12*1024**3:
                return
            path = folder/f'{seed}.gz'
            if path.exists():
                unpack(path,seed,'test')
                continue
            batch = []
            for name in clips('test'):
                scene = draw(name,seed,cache,fleet)
                size,offset = design(seed,name)
                for switch,data,selected,truth in challenge(scene,name,seed):
                    if stop():
                        return
                    batch.extend(sample(scene,data,selected,truth,switch+offset,size))
            raw = compress(batch)
            blob = gzip.compress(seed.to_bytes(8,'little')+sha256(raw).digest()+raw,
                                 compresslevel=2,mtime=0)
            if stop() or total+len(blob)>LIMIT:
                return
            tmp = path.with_suffix('.part')
            tmp.write_bytes(blob)
            unpack(tmp,seed,'test')
            tmp.replace(path)
            total += len(blob)
            print(seed,total,flush=True)


def data(folder):
    if json.loads((folder/'design.json').read_text())!=plan():
        raise ValueError('changed calibration inputs')
    lengths,rows,labels = [],[],[]
    for seed in range(FIRST,FIRST+N):
        ns,a = unpack(folder/f'{seed}.gz',seed,'test')
        lengths.append(ns)
        rows.append(a)
        for name in clips('test'):
            size,_ = design(seed,name)
            labels.extend([size*s for s in SIGNS]*len(CASES))
    a = np.concatenate(rows)
    ns = np.concatenate(lengths).astype(int)
    x = a[:,len(META):].reshape(-1,len(POLICIES),len(FEATURES)).astype(float)
    return a[:,:len(META)],x,ns,np.repeat(labels,ns)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    run(a.cache,a.folder,a.until.timestamp())
