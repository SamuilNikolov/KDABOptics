"""Paired comparison of candidate queue corrections and receiver blackouts."""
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
from .freshness_trials import draw
from .queue_support import Clock,RULES as METHODS
from .joint_fault_trials import release
from .latency_run import exclusive,save
from .pulse_trials import schedule
from .receipt_switch_trials import conditions,SIZES,OFFSETS
from .revision_trials import clips,sample
from .state_stamp_trials import compact,FIELDS
from .station_repair import calibration
from .station_repair_trials import plan as source
from .station_trials import CONTEXTS,clock,background,observe

FIRST,N = 818004,96
CASES = ('normal','queue','queue_drift','renewal_queue','alias','missed_queue',
         'others_only','blackout','shared_blackout','cycle_blackout','partial','stagger',
         'target_only','state_age')
SHAPE = (len(clips('test')),len(CASES),len(METHODS),3,len(FIELDS))


def design(seed):
    if not FIRST<=seed<FIRST+N:
        raise ValueError('invalid seed')
    return SIZES[(seed-FIRST)%4],OFFSETS[((seed-FIRST)//4)%3]


def blackout(scene,name,seed,when,duration):
    """Drop side receipts before joining to the 1 Hz API, leaving the API untouched."""
    case,_,data,events,truth = next(schedule(scene,name,seed))
    if case!='normal':
        raise ValueError('unexpected source')
    kept = [e for e in events if e[1] or not when<=e[3].epoch<when+duration]
    return when,data,release(scene,kept),truth,[(a,o.epoch) for a,k,_,o in kept if k==0]


def corrections(selected,events,receipts,cut):
    model = Clock(cut)
    lags = [model.update(t,arrival,events,receipts) for t,arrival in selected.values()]
    return {m:tuple(v[m] for v in lags) for m in METHODS}


def move(data,selected,truth,lags):
    p = data['point'].copy()
    if len({truth[i] for i in selected})!=len(selected):
        raise ValueError('duplicate payload')
    for i,d in zip(selected,lags,strict=True):
        j = truth[i]
        p[j] += d*data['velocity'][j]
    return dict(data,point=p)


def trial(scene,name,seed,stop,cuts):
    size,offset = design(seed)
    draws = {key:fields for key,*fields in conditions(scene,name,seed)}
    start = scene[2][0]['t']
    change,delay = clock(name,seed)
    peers = background(name,seed)
    out = np.zeros(SHAPE[1:],dtype='<f4')
    cache = {}
    for c,case in enumerate(CASES):
        if case in ('shared_blackout','cycle_blackout'):
            mode,target = 'blackout',case
            dt = delay if case=='shared_blackout' else .5
            draws[target] = blackout(scene,name,seed,start+change,dt)
        else:
            target,mode = CONTEXTS[case]
            dt = delay
        switch,data,selected,truth,receipts = draws[target]
        if abs(change+start-switch)>1e-6:
            raise ValueError('inconsistent schedule')
        events = observe(peers,12,mode,change,dt)+start
        options = corrections(selected,events,receipts,cuts[12])
        for m,rule in enumerate(METHODS):
            if stop():
                return None
            steps = options[rule]
            key = target,steps
            if key not in cache:
                adjusted = move(data,selected,truth,steps)
                result = sample(scene,adjusted,selected,truth,switch+offset,size,case,seed,name)
                cache[key] = [compact(result[k]) for k in ('0','1','-1')]
            out[c,m] = cache[key]
    return out


def plan():
    return dict(source(),**{m:sha256(Path(__file__).with_name(m+'.py').read_bytes().replace(
        b'\r\n',b'\n')).hexdigest() for m in ('queue_support','gap_trials')})


def decode(path,seed):
    blob = gzip.decompress(path.read_bytes())
    if blob[:8]!=seed.to_bytes(8,'little') or sha256(blob[40:]).digest()!=blob[8:40]:
        raise ValueError('corrupt checkpoint')
    a = np.frombuffer(blob[40:],dtype='<f4').reshape(SHAPE)
    if not np.isfinite(a).all():
        raise ValueError('invalid trial')
    return a


def run(cache,folder,deadline):
    folder.mkdir(parents=True,exist_ok=True)
    with exclusive(folder):
        manifest = folder/'design.json'
        if manifest.exists() and json.loads(manifest.read_text())!=plan():
            raise ValueError('different study')
        if not manifest.exists():
            save(manifest,plan())
        fleet,cuts = Fleet(),calibration()
        total = sum(p.stat().st_size for p in folder.glob('*.gz'))
        def stop():
            return time.time()>=deadline or (folder/'STOP').exists() or (folder.parent/'STOP').exists()
        for seed in range(FIRST,FIRST+N):
            if stop() or shutil.disk_usage(folder).free<12*1024**3:
                return
            path = folder/f'{seed}.gz'
            if path.exists():
                decode(path,seed)
                continue
            batch = []
            for name in clips('test'):
                a = trial(draw(name,seed,cache,fleet),name,seed,stop,cuts)
                if a is None:
                    return
                batch.append(a)
            raw = np.stack(batch).tobytes()
            blob = gzip.compress(seed.to_bytes(8,'little')+sha256(raw).digest()+raw,
                                 compresslevel=3,mtime=0)
            if stop() or total+len(blob)>64*1024**2:
                return
            tmp = path.with_suffix('.part')
            tmp.write_bytes(blob)
            decode(tmp,seed)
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
        p.error('deadline must be within ten hours')
    run(a.cache,a.folder,a.until.timestamp())
