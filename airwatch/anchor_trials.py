"""Current camera projection alongside history fits, with independent timing draws."""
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
from . import rebound_trials as parent
from . import shape_trials as shape
from .freshness_trials import draw,signature
from .latency_run import exclusive,save
from .rebound import FEATURES,POLICIES,prefixes
from .revision_trials import clips

SETS = dict(dev=('train',827004,48),test=('test',828000,120))
CASES = shape.CASES
META = shape.META
WIDTH = len(META)+len(parent.FIELDS)+len(FEATURES)*len(POLICIES)


def design(split,seed,name):
    role,start,n = SETS[split]
    if not start<=seed<start+n or name not in clips(role):
        raise ValueError('outside study')
    rng = np.random.default_rng(int(signature(['anchor',seed,name])[:16],16))
    return rng.uniform(10.,65.),rng.uniform(-3.,3.)


def extract(arm,epochs,dt,shift):
    x = arm[:,len(parent.META):]
    arr = np.zeros((len(x),WIDTH),dtype='<f8')
    arr[:,len(META):len(META)+len(parent.FIELDS)] = x
    for i,row in enumerate(arm):
        if not x[i,0]:
            continue
        # This lookup only supplies scoring metadata, after optical linkage.
        j = epochs[x[i,2]]
        if (dt[j]<0.)!=bool(row[1]):
            raise ValueError('misaligned truth')
        past = shift[:j+1]
        arr[i,:len(META)] = [row[0],dt[j],*row[2:5],shift[j],
                             past.min(initial=0.),past.max(initial=0.)]
    for i,values in prefixes(x):
        arr[i,-values.size:] = values.ravel().astype('<f4')
    return arr


def sample(scene,src,keep,lookup,onset,amount,case):
    dt = src['pulse']-onset
    fraction = shape.profile(dt,case)
    # The axis is read only by the simulator when adding the position error.
    adjusted = dict(src,axis=src['axis']*fraction[:,None])
    arms = parent.sample(scene,adjusted,keep,lookup,onset,amount)
    zero = scene[2][0]['t']
    epochs = {t-zero:lookup[i] for i,(t,_) in keep.items()}
    if len(epochs)!=len(keep):
        raise ValueError('duplicate comparison time')
    return [extract(a,epochs,dt,s*amount*fraction) for s,a in zip(parent.SIGNS,arms,strict=True)]


def plan():
    return dict(shape.plan(),anchor=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest())


def encode(seed,batch):
    lengths = np.array(list(map(len,batch)),dtype='<u2')
    a = np.concatenate(batch)
    if a.shape!=(int(lengths.sum()),WIDTH) or not np.isfinite(a).all():
        raise ValueError('invalid dimensions')
    raw = lengths.tobytes()+a.astype('<f8').tobytes()
    return gzip.compress(seed.to_bytes(8,'little')+sha256(raw).digest()+raw,
                         compresslevel=2,mtime=0)


def unpack(path,seed,role):
    blob = gzip.decompress(path.read_bytes())
    raw = blob[40:]
    if blob[:8]!=seed.to_bytes(8,'little') or sha256(raw).digest()!=blob[8:40]:
        raise ValueError('corrupt anchor cache')
    n = len(clips(role))*len(CASES)*len(parent.SIGNS)
    ns = np.frombuffer(raw,dtype='<u2',count=n)
    a = np.frombuffer(raw,dtype='<f8',offset=n*2).reshape(-1,WIDTH)
    if ns.sum()!=len(a) or not np.isfinite(a).all():
        raise ValueError('incomplete anchor cache')
    return ns,a


def data(folder,split):
    if json.loads((folder/'design.json').read_text())!=plan():
        raise ValueError('changed study')
    role,start,n = SETS[split]
    parts = [unpack(folder/f'{i}.gz',i,role) for i in range(start,start+n)]
    ns,rows = (np.concatenate(items) for items in zip(*parts,strict=True))
    k = len(META)+len(parent.FIELDS)
    x = rows[:,k:].reshape(-1,len(POLICIES),len(FEATURES))
    return rows[:,:len(META)],rows[:,len(META):k],x,ns.astype(int)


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
        for split,(role,start,n) in SETS.items():
            for seed in range(start,start+n):
                if stop() or shutil.disk_usage(folder).free<12*1024**3:
                    return
                path = folder/f'{seed}.gz'
                if path.exists():
                    unpack(path,seed,role)
                    continue
                batch = []
                for name in clips(role):
                    scene = draw(name,seed,cache,fleet)
                    size,offset = design(split,seed,name)
                    for case,switch,src,keep,lookup in shape.histories(scene,name,seed):
                        if stop():
                            return
                        batch.extend(sample(scene,src,keep,lookup,switch+offset,size,case))
                blob = encode(seed,batch)
                if stop() or total+len(blob)>160*1024**2:
                    return
                tmp = path.with_suffix('.part')
                tmp.write_bytes(blob)
                unpack(tmp,seed,role)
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
    run(a.cache,a.folder,a.until.timestamp())
