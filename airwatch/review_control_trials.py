"""Independent controls for a family of four looks at the same report."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

import numpy as np

from . import review_clock_trials as paired
from . import rebound_trials as replay

SETS = ('nominal','long')
START,N = 878000,64


def plan(split):
    if split not in SETS:
        raise ValueError('unknown control sample')
    source = sha256(Path(__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    return dict(paired.plan('together'),control_source=source,control_split=split)


def design(split,seed,name):
    if (split not in SETS or not START<=seed<START+N or name not in paired.clips('train')):
        raise ValueError('invalid control assignment')
    rng = np.random.default_rng(int(paired.signature(['review-control',seed,name])[:16],16))
    sign,u = rng.choice([-1.,1.]),rng.uniform()
    clock = 'together' if rng.uniform()<.5 else 'separate'
    return sign,(.1+4.7*u if split=='nominal' else 4.8+1.2*u),clock


def batch(seed,split,cache,fleet,stop):
    for name in paired.clips('train'):
        scene = paired.draw(name,seed,cache,fleet)
        sign,extra,clock = design(split,seed,name)
        for camera,switch,src,keep,lookup,_ in paired.conditions(clock,scene,name,seed,sign,extra):
            if stop():
                return
            # Retain just the unmodified arm. Its observation columns are independent
            # of the onset clock, verification labels and arm identity.
            arm = replay.sample(camera,src,keep,lookup,switch,0.)[0]
            yield arm[:,[0,*range(len(replay.META),replay.WIDTH)]]


def read(path,seed):
    with np.load(path,allow_pickle=False) as data:
        ns,rows = data['n'],data['rows']
        if (data['seed'].item()!=seed or ns.dtype.kind!='u' or
                ns.shape!=(len(paired.clips('train'))*len(paired.CASES),) or
                rows.shape!=(int(ns.sum()),1+len(replay.FIELDS)) or
                not np.isfinite(rows).all()):
            raise ValueError('invalid control archive')
        return ns,rows


def folder(root,split):
    return root/('ReviewControl'+split.capitalize())


def run(root,cache,split,deadline):
    out = folder(root,split)
    out.mkdir(parents=True,exist_ok=True)
    with paired.exclusive(out):
        manifest = out/'plan.json'
        if not manifest.exists():
            paired.save(manifest,plan(split))
        if json.loads(manifest.read_text())!=plan(split):
            raise ValueError('changed design')
        def stop():
            return (time.time()>=deadline or (root/'STOP').exists() or (out/'STOP').exists())
        fleet = paired.Fleet()
        total = sum(path.stat().st_size for path in out.glob('*.npz'))
        for seed in range(START,START+N):
            if stop() or shutil.disk_usage(out).free<12*1024**3:
                return
            path = out/f'{seed}.npz'
            if path.exists():
                read(path,seed)
                continue
            arms = list(batch(seed,split,cache,fleet,stop))
            if stop():
                return
            tmp = path.with_suffix('.part')
            with tmp.open('wb') as f:
                np.savez_compressed(f,seed=seed,n=np.array(list(map(len,arms)),dtype='<u2'),
                                    rows=np.concatenate(arms))
            read(tmp,seed)
            total += tmp.stat().st_size
            if total>64*1024**2 or stop():
                return
            tmp.replace(path)
            print(seed,total,flush=True)


def data(root,split):
    out = folder(root,split)
    if json.loads((out/'plan.json').read_text())!=plan(split):
        raise ValueError('control manifest mismatch')
    parts = [read(out/f'{i}.npz',i) for i in range(START,START+N)]
    ns,rows = (np.concatenate(z) for z in zip(*parts,strict=True))
    # Only the first column holds clocks. No class or displacement labels here.
    return rows[:,:1],rows[:,1:],None,ns.astype(int)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('root',type=Path)
    p.add_argument('split',choices=SETS)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    run(a.root,a.cache,a.split,a.until.timestamp())
