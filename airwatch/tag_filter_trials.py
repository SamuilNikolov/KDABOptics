"""Smooth noisy sample timestamps before 1 Hz optical association."""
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
from .rebound_trials import FIELDS,conditions
from .revision_trials import clips

from . import tag_transfer_trials as transfer
from .tag_filter import Age,RULES

SETS = dict(dev=('train',848004,24),test=('test',849000,120))
CASES = tuple((sigma,rule) for sigma in (50,200,500) for rule in RULES)


def design(split,seed,name):
    role,start,n = SETS[split]
    if not start<=seed<start+n or name not in clips(role):
        raise ValueError('outside study')
    rng = np.random.default_rng(int(signature(['age-mixture',seed,name])[:16],16))
    return rng.uniform(10.,65.),rng.uniform(-3.,3.),rng.choice([-1.,1.])


def filtered(selected,lookup,stamp,rule):
    model = Age(rule)
    out = np.full(len(stamp),np.nan)
    seen = set()
    for i,(epoch,_) in selected.items():
        j = lookup[i]
        if j in seen:
            raise ValueError('repeated position')
        seen.add(j)
        value = model.update(epoch,stamp[j])
        if value is not None:
            out[j] = value
    return out


def conditions_for(scene,name,seed,sign):
    bank = {c:(t,src,keep,lookup,args)
            for c,t,src,keep,lookup,args in conditions(scene,name,seed)}
    switch,src,_,lookup,args = bank['onset']
    pulse,actual,noise,_,_,_ = args
    keep = bank['outage'][2]
    extra = aids.faults.older(scene[0],src,actual,switch)
    drift = bank['drift'][1]
    raw = dict(extra,velocity=extra['velocity']+(drift['velocity']-src['velocity']))
    corrected = aids.references(np.array([f['t'] for f in scene[2]]),switch,name,seed,sign)[1]
    calibrated = aids.marks.rotated(scene,corrected)
    for sigma,rule in CASES:
        observed = actual-.45*(pulse>=switch)+.001*sigma*noise
        timing = filtered(keep,lookup,observed,rule)
        data,chosen = aids.advance(raw,keep,lookup,timing)
        yield calibrated,switch,data,chosen,lookup,'ordinary'


def plan():
    if len(CASES)!=len(anchor.CASES):
        raise ValueError('wrong archive dimensions')
    def digest(path):
        return sha256(path.read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    return dict(transfer.plan(),filters=[list(c) for c in CASES],smoothing=digest(Path(__file__)),
                age_filter=digest(Path(__file__).with_name('tag_filter.py')))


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
                    for camera,switch,src,keep,lookup,shape in conditions_for(scene,name,seed,sign):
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
