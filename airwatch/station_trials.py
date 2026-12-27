"""Add independent synthetic background clocks to delivered optical prefixes."""
import argparse
from datetime import datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

import numpy as np

from .freshness_trials import signature
from .latency_run import exclusive,save
from .phase_trials import SETS,CASES,design,clips,decode,plan as source
from .station_gap import measure

COUNTS = (4,12,32)
# First field selects the target history. Second selects only background timing.
CONTEXTS = dict(normal=('normal','none'),renewal=('renewal','none'),
                wander=('wander','none'),queue=('queue','common'),
                queue_drift=('queue_drift','common'),renewal_queue=('renewal_queue','common'),
                wander_queue=('wander_queue','common'),alias=('alias','period'),
                missed_queue=('missed_queue','loss'),state_age=('state_age','none'),
                target_only=('queue','none'),others_only=('normal','common'),
                blackout=('normal','blackout'),partial=('queue','partial'),
                stagger=('queue','stagger'),clear=('clear','clear'),
                loss=('normal','loss_only'))


def clock(name,seed):
    # Match the two environmental draws in pulse_trials.schedule. These
    # control the simulator only. No time of change is passed to measure().
    rng = np.random.default_rng(int(signature(['pulse_clock',name,seed])[:16],16))
    return rng.uniform(5.,8.5),rng.uniform(.16,.64)


def background(name,seed):
    rng = np.random.default_rng(int(signature(['background',name,seed])[:16],16))
    shape = (max(COUNTS),100)
    start = rng.uniform(-15.,-14.5,(shape[0],1))
    # Half of the streams renew, the rest have bounded phase error.
    regular = start+np.arange(shape[1])*.5+rng.uniform(-.05,.05,shape)
    renewal = start+np.cumsum(rng.uniform(.4,.6,shape),axis=1)
    stamps = np.where(rng.random((shape[0],1))<.5,regular,renewal)
    return (stamps,rng.random(shape),rng.lognormal(np.log(.003),.35,shape),
            rng.lognormal(np.log(.009),.45,shape),rng.uniform(-.30,.30,(shape[0],1)))


def observe(data,count,mode,switch,delay):
    t,loss,transit,inbox,skew = (x[:count] for x in data)
    keep = loss>=(.4 if mode in ('loss','loss_only') else .15)
    queued = t>=switch
    if mode in ('none','loss_only'):
        queued = False
    elif mode=='period':
        delay = .5
    elif mode=='blackout':
        keep &= ~((t>=switch) & (t<switch+delay))
        queued = False
    elif mode=='partial':
        queued[count//2:] = False
    elif mode=='stagger':
        queued = t>=switch+skew
    elif mode=='clear':
        queued = t<switch
    elif mode not in ('common','loss'):
        raise ValueError('unknown clock')
    capture = t+delay*queued+transit
    return np.column_stack(((capture+inbox)[keep],capture[keep]))


def layout(lengths,context):
    # Include all three paired arms even if one of the histories is silent.
    k = CASES.index(CONTEXTS[context][0])
    groups = lengths.reshape(-1,len(CASES),3)[:,k,:]
    return groups.reshape(-1)


def batch(split,seed,x,lengths,stop):
    offset = design(split,seed)[1]
    scenarios = {c:[] for c in CONTEXTS}
    boundaries = np.r_[0,np.cumsum(lengths,dtype=np.int64)]
    for j,name in enumerate(clips(SETS[split][0])):
        if stop():
            return None
        switch,delay = clock(name,seed)
        data = background(name,seed)
        cache,record = {},{}
        for c,(case,mode) in CONTEXTS.items():
            k = 3*(j*len(CASES)+CASES.index(case))
            start,end = boundaries[k],boundaries[k+3]
            values = np.zeros((end-start,len(COUNTS)),dtype='<f4')
            for h,n in enumerate(COUNTS):
                if (n,mode) not in cache:
                    cache[n,mode] = observe(data,n,mode,switch,delay)
                for i,relative in enumerate(x[start:end,2]):
                    # Join the simulation time only, rounding down by 10 us
                    # to accommodate float32 replay offset quantization.
                    now = switch+offset+float(relative)-.00001
                    if (n,mode,now) not in record:
                        gap = measure(cache[n,mode],now)
                        record[n,mode,now] = gap.score if gap else 0.
                    values[i,h] = record[n,mode,now]
            scenarios[c].append(values)
    return np.concatenate([v for group in scenarios.values() for v in group])


def plan():
    return dict(source(),**{m:sha256(Path(__file__).with_name(m+'.py').read_bytes().replace(
        b'\r\n',b'\n')).hexdigest() for m in ('station_trials','station_gap')})


def restore(path,seed,lengths):
    blob = gzip.decompress(path.read_bytes())
    if blob[:8]!=seed.to_bytes(8,'little') or sha256(blob[40:]).digest()!=blob[8:40]:
        raise ValueError('invalid station checkpoint')
    scores = np.frombuffer(blob[40:],dtype='<f4').reshape(-1,len(COUNTS))
    sizes = [int(layout(lengths,c).sum()) for c in CONTEXTS]
    if sum(sizes)!=len(scores) or not np.isfinite(scores).all():
        raise ValueError('bad history shape')
    return dict(zip(CONTEXTS,np.split(scores,np.cumsum(sizes)[:-1]),strict=True))


def run(folder,out,deadline):
    if json.loads((folder/'design.json').read_text())!=source():
        raise ValueError('different camera replay')
    out.mkdir(exist_ok=True,parents=True)
    with exclusive(out):
        manifest = out/'design.json'
        if manifest.exists() and json.loads(manifest.read_text())!=plan():
            raise ValueError('different station experiment')
        if not manifest.exists():
            save(manifest,plan())
        total = sum(p.stat().st_size for p in out.glob('*.gz'))
        def stop():
            return time.time()>=deadline or (out/'STOP').exists() or (out.parent/'STOP').exists()
        for split,(role,start,n) in SETS.items():
            for seed in range(start,start+n):
                if stop() or shutil.disk_usage(out).free<12*1024**3:
                    return
                path = out/f'{seed}.gz'
                if not (folder/path.name).exists():
                    print('pending source',seed,flush=True)
                    return
                x,lengths = decode(folder/path.name,seed,role)
                if path.exists():
                    restore(path,seed,lengths)
                    continue
                a = batch(split,seed,x,lengths,stop)
                if a is None:
                    return
                raw = a.tobytes()
                blob = gzip.compress(seed.to_bytes(8,'little')+sha256(raw).digest()+raw,
                                     compresslevel=3,mtime=0)
                if stop() or total+len(blob)>48*1024**2:
                    return
                tmp = path.with_suffix('.part')
                tmp.write_bytes(blob)
                restore(tmp,seed,lengths)
                tmp.replace(path)
                total += len(blob)
                print(split,seed,total,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    run(a.folder,a.out,a.until.timestamp())
