"""Independent changing measurement clocks on 1 Hz optical histories."""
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

from . import tag_precision_trials as steady

SETS = dict(fit=('train',846000,36),test=('test',847008,120))
CASES = ('ms50','ms200','ms500','rise','fall','burst','jump','walk','carry')


def design(split,seed,name):
    role,start,n = SETS[split]
    if not start<=seed<start+n or name not in clips(role):
        raise ValueError('outside study')
    rng = np.random.default_rng(int(signature(['changing-tag',seed,name])[:16],16))
    return rng.uniform(10.,65.),rng.uniform(-3.,3.),rng.choice([-1.,1.])


def tags(epoch,noise,dt,jump,rng):
    if (epoch.ndim!=1 or not len(epoch) or not epoch.shape==noise.shape==dt.shape==jump.shape
            or not np.isfinite([epoch,noise,dt,jump]).all() or (np.diff(dt)<=0.).any()):
        raise ValueError('invalid test clock')
    base = epoch+.05*noise
    walk = np.cumsum(rng.normal(0.,.10,len(epoch)))
    prior = np.r_[base[0],base[:-1]]
    return dict(ms50=base,ms200=epoch+.2*noise,ms500=epoch+.5*noise,
                rise=epoch+np.where(dt>=0.,.3,.05)*noise,
                fall=epoch+np.where(dt>=0.,.05,.3)*noise,
                burst=epoch+np.where((dt>=0.)&(dt<3.),.5,.05)*noise,
                jump=base+jump,walk=base+walk,
                carry=np.where(rng.random(len(epoch))<.15,prior,base))


def transfer(scene,name,seed,sign):
    bank = {c:(t,src,keep,lookup,args)
            for c,t,src,keep,lookup,args in conditions(scene,name,seed)}
    switch,src,_,lookup,args = bank['onset']
    pulse,actual,noise,_,jump,_ = args
    keep = bank['outage'][2]
    extra = aids.faults.older(scene[0],src,actual,switch)
    drift = bank['drift'][1]
    raw = dict(extra,velocity=extra['velocity']+(drift['velocity']-src['velocity']))
    rng = np.random.default_rng(int(signature(['clock-transfer',seed,name])[:16],16))
    stamps = tags(actual-.45*(pulse>=switch),noise,pulse-switch,jump,rng)
    corrected = aids.references(np.array([f['t'] for f in scene[2]]),switch,name,seed,sign)[1]
    calibrated = aids.marks.rotated(scene,corrected)
    for case in CASES:
        data,chosen = aids.advance(raw,keep,lookup,stamps[case])
        yield calibrated,switch,data,chosen,lookup,'ordinary'


def plan():
    if len(CASES)!=len(anchor.CASES):
        raise ValueError('wrong archive dimensions')
    return dict(steady.plan(),moving=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest(),held=list(CASES))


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
            conditions_for = steady.conditions_for if split=='fit' else transfer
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
