"""Re-evaluate missing state timestamps with explicit buffer release times."""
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
from .latency_run import exclusive,save
from .revision_trials import clips,sample
from .state_stamp import project
from .state_stamp_trials import (FIELDS,compact,conditions,stamps,prepare,
                                 plan as source,SIZES,OFFSETS)
from .tag_gap import Bridge,Observation,METHODS as BRIDGES

FIRST,N = 812004,120
CASES = ('baseline','onset','recovery','drift')
METHODS = ('missing','hold','ms50',*BRIDGES)
SHAPE = (len(clips('test')),len(CASES),len(METHODS),3,len(FIELDS))


def design(seed):
    if not FIRST<=seed<FIRST+N:
        raise ValueError('invalid seed')
    return SIZES[(seed-FIRST)%4],OFFSETS[((seed-FIRST)//4)%3]


def pipeline(selected,data,truth,observed,method):
    bridge = Bridge(method)
    stream = []
    for i,(epoch,arrival) in selected.items():
        stream.extend(bridge.push(Observation(i,epoch,arrival,observed[truth[i]])))
    if selected:
        stream.extend(bridge.advance(bridge.now+3.))
    corrected = data['point'].copy()
    chosen = {}
    for r in stream:
        j = truth[r.key]
        t,arrival = selected[r.key]
        if not arrival<=r.at<=t+3. or r.key in chosen:
            raise ValueError('noncausal release')
        chosen[r.key] = t,r.at
        corrected[j] = project(corrected[j],data['velocity'][j],t,t-r.lag)
    return chosen,dict(data,point=corrected)


def trial(scene,name,seed,stopped=lambda:False):
    size,offset = design(seed)
    out = np.zeros(SHAPE[1:],dtype='<f4')
    for c,(case,switch,data,selected,truth,args) in enumerate(conditions(scene,name,seed)):
        if c>=len(CASES):
            break
        if case!=CASES[c]:
            raise ValueError('unexpected timing condition')
        missing = stamps(*args,'missing')
        for m,method in enumerate(METHODS):
            if stopped():
                return None
            if method in BRIDGES:
                passed,series = pipeline(selected,data,truth,missing,method)
            else:
                passed = selected
                series = prepare(data,selected,truth,stamps(*args,method),method=='hold')
            events = sample(scene,series,passed,truth,switch+offset,size,case,seed,name)
            out[c,m] = [compact(events[k]) for k in ('0','1','-1')]
    return out


def plan():
    return dict(source(),**{m:sha256(Path(__file__).with_name(m+'.py').read_bytes().replace(
        b'\r\n',b'\n')).hexdigest() for m in ('tag_gap','tag_gap_trials')})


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
        fleet = Fleet()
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
                a = trial(draw(name,seed,cache,fleet),name,seed,stop)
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
