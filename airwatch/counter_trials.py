"""Counterfactual independent and common-mode sample timing channels."""
import argparse
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import shutil
import time

import numpy as np

from . import relative_trials as source
from .latency_run import exclusive

PANELS = ('cancel','small','dynamic','transfer')
FIELDS = ('full','loss','slip','aligned','pulse')
DIRECTORY = 'CounterClock'


def simulate(pulse,actual,switch,zero,name,seed):
    rng = np.random.default_rng(int(source.signature(['counter-clock',name,seed])[:16],16))
    offset = rng.uniform(-100.,100.)
    scale = 1.+rng.uniform(-.0005,.0005)
    missing = rng.random(len(pulse))<.15
    fault = rng.choice((-1.,1.))*(pulse>=zero+rng.uniform(4.,11.))
    jitter = np.clip(rng.normal(size=len(pulse)),-3.,3.)*.035
    def stamp(t):
        return .05*np.rint((offset+(t-zero)*scale+jitter)/.05)
    full = stamp(actual)
    return np.column_stack((full,np.where(missing,np.nan,full),stamp(actual+.90*fault),
                            stamp(actual-.90*(pulse>=switch)),stamp(pulse)))


def samples(scene,name,seed,panel,ns,rows,reference):
    bank = {k:(s,d,keep,lookup,args) for k,s,d,keep,lookup,args in
            source.conditions(scene,name,seed)}
    switch,_,_,lookup,args = bank['baseline']
    pulse,normal = args[:2]
    zero = scene[2][0]['t']
    epochs = {t-zero:lookup[i] for i,(t,_) in bank['outage'][2].items()}
    case = np.repeat(np.arange(9),ns.reshape(9,3).sum(1))
    use = np.flatnonzero(rows[:,0])
    index = np.array([epochs[t] for t in rows[use,2]],int)
    dts = source.extra(panel,switch,pulse,normal,bank['onset'][4][1])
    def make(f):
        return np.asarray([f(pulse,normal-dt,switch,zero,name,seed) for dt in dts])[
            case[use],index]
    if not np.array_equal(make(source.simulate),reference[use],equal_nan=True):
        raise ValueError('different primary timing archive')
    out = np.full((len(rows),len(FIELDS)),np.nan)
    out[use] = make(simulate)
    return out


def fingerprint(m):
    return source.signature([source.fingerprint(m,'test'),
                             sha256(Path(__file__).read_bytes().replace(
                                 b'\r\n',b'\n')).hexdigest()])


def read(root,panel):
    m,_ = source.study(panel,'test')
    with np.load(root/DIRECTORY/f'{panel}.npz',allow_pickle=False) as f:
        if f['design'].item()!=fingerprint(m):
            raise ValueError('invalid counter study')
        data = f['tags']
    if data.ndim!=2 or data.shape[1]!=len(FIELDS) or np.isinf(data).any():
        raise ValueError('unexpected counter data')
    return data


def run(cache,root,deadline):
    folder = root/DIRECTORY
    folder.mkdir(parents=True,exist_ok=True)
    def stop():
        return (time.time()>=deadline or (folder/'STOP').exists() or (root/'STOP').exists()
                or shutil.disk_usage(folder).free<12*1024**3)
    with exclusive(folder):
        fleet = source.Fleet()
        for panel in PANELS:
            if stop():
                return
            dest = folder/f'{panel}.npz'
            if dest.exists():
                read(root,panel)
                continue
            m,_ = source.study(panel,'test')
            role,start,n = m.SETS['test']
            _,rows,ns,primary = source.read(root,panel,'test')
            clips = source.clips(role)
            lengths = iter(ns.reshape(-1,27))
            offset = 0
            batch = []
            for seed in range(start,start+n):
                if stop():
                    return
                for name in clips:
                    sizes = next(lengths)
                    end = offset+int(sizes.sum())
                    scene = source.draw(name,seed,cache,fleet)
                    batch.append(samples(scene,name,seed,panel,sizes,rows[offset:end],
                                         primary[offset:end]))
                    offset = end
            if next(lengths,None) is not None or offset!=len(rows):
                raise ValueError('unaligned histories')
            if stop():
                return
            tmp = dest.with_suffix('.part')
            with tmp.open('wb') as f:
                np.savez_compressed(f,tags=np.concatenate(batch),design=fingerprint(m))
            tmp.replace(dest)
            print(panel,dest.stat().st_size,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('root',type=Path)
    p.add_argument('--until',required=True,type=datetime.fromisoformat)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    run(a.cache,a.root,a.until.timestamp())
