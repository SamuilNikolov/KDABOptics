"""Retain anonymous inter-receipt intervals for a fresh cadence study."""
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
from .freshness import Fix
from .freshness_trials import draw
from .latency_run import exclusive,save
from .receipt_switch import cadence,FIELDS
from .receipt_switch_trials import (CASES,SIGNS,SIZES,OFFSETS,COLUMNS,conditions,
                                    sample,frozen,plan as source)
from .revision_trials import clips

SETS = dict(dev=('train',813000,36),test=('test',814008,120))
MAX_GAPS = 31
WIDTH = len(COLUMNS)+MAX_GAPS


def design(split,seed):
    _,start,n = SETS[split]
    i = seed-start
    if not 0<=i<n:
        raise ValueError('invalid seed')
    return SIZES[i%4],OFFSETS[(i//4)%3]


def intervals(receipts,now):
    """Anonymous intervals only. Zero-pad after the final genuine gap."""
    t = sorted(set(t for arrival,t in receipts if arrival<=now and now-18.<=t<=now))
    stats = cadence(t)
    gaps = np.zeros(MAX_GAPS,dtype='<f4')
    dt = np.diff(t[-32:])
    gaps[:len(dt)] = dt
    return np.array([stats[k] for k in FIELDS],dtype='<f4'),gaps


def extend(arms,selected,receipts,onset):
    # The original simulator stores decision time relative to onset as float32.
    # Join back to exact release ticks, without rounding any availability checks.
    # Reject collisions and check every original timing field bit for bit.
    ticks = {}
    for t,arrival in selected.values():
        now = Fix(t,arrival,None,.6).due
        key = np.float32(now-onset)
        if ticks.setdefault(key,now)!=now:
            raise ValueError('ambiguous decision time')
    known = {}
    for arm in arms:
        out = np.empty((len(arm),WIDTH),dtype='<f4')
        out[:,:len(COLUMNS)] = arm
        for i,row in enumerate(arm):
            key = row[COLUMNS.index('delay')]
            if key not in known:
                known[key] = intervals(receipts,ticks[key])
            original,gaps = known[key]
            if not np.array_equal(row[6:],original):
                raise ValueError('inconsistent receipt prefix')
            out[i,len(COLUMNS):] = gaps
        yield out


def plan():
    return dict(source(),phase_trials=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest())


def decode(path,seed,role):
    blob = gzip.decompress(path.read_bytes())
    if blob[:8]!=seed.to_bytes(8,'little') or sha256(blob[40:]).digest()!=blob[8:40]:
        raise ValueError('inconsistent checkpoint')
    n = len(clips(role))*len(CASES)*len(SIGNS)
    lengths = np.frombuffer(blob,dtype='<u2',offset=40,count=n)
    x = np.frombuffer(blob,dtype='<f4',offset=40+2*n).reshape(-1,WIDTH)
    if len(x)!=lengths.sum() or not np.isfinite(x).all():
        raise ValueError('invalid phase records')
    return x,lengths


def run(cache,folder,deadline):
    folder.mkdir(exist_ok=True,parents=True)
    with exclusive(folder):
        manifest = folder/'design.json'
        if manifest.exists() and json.loads(manifest.read_text())!=plan():
            raise ValueError('different study')
        if not manifest.exists():
            save(manifest,plan())
        spec,fleet = frozen(),Fleet()
        total = sum(p.stat().st_size for p in folder.glob('*.gz'))
        def stop():
            return time.time()>=deadline or (folder/'STOP').exists() or (folder.parent/'STOP').exists()
        for split,(role,start,n) in SETS.items():
            for seed in range(start,start+n):
                if stop() or shutil.disk_usage(folder).free<12*1024**3:
                    return
                path = folder/f'{seed}.gz'
                if path.exists():
                    decode(path,seed,role)
                    continue
                size,offset = design(split,seed)
                batch = []
                for name in clips(role):
                    scene = draw(name,seed,cache,fleet)
                    for expected,fields in zip(CASES,conditions(scene,name,seed),strict=True):
                        if stop():
                            return
                        case,switch,data,selected,truth,receipts = fields
                        if case!=expected:
                            raise ValueError('unexpected case order')
                        onset = switch+offset
                        arms = sample(scene,data,selected,truth,receipts,onset,size,spec)
                        batch.extend(extend(arms,selected,receipts,onset))
                raw = np.array([len(a) for a in batch],dtype='<u2').tobytes()+np.concatenate(batch).tobytes()
                blob = gzip.compress(seed.to_bytes(8,'little')+sha256(raw).digest()+raw,
                                     compresslevel=3,mtime=0)
                if stop() or total+len(blob)>96*1024**2:
                    return
                tmp = path.with_suffix('.part')
                tmp.write_bytes(blob)
                decode(tmp,seed,role)
                tmp.replace(path)
                total += len(blob)
                print(split,seed,total,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    run(a.cache,a.folder,a.until.timestamp())
