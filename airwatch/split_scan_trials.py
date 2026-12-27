"""Retain every camera-supported prefix for timing-blind detector comparisons."""
import argparse
from dataclasses import replace
from datetime import datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

import numpy as np

from flight import Fleet
from .freshness import Fix,triple
from .freshness_trials import SharedCamera,draw,score,signature,timeline
from .latency_run import exclusive,save
from .ray_path import PathMonitor
from .revision_trials import clips
from .split_scan import FIELDS,candidates
from .state_stamp_trials import CASES,SIZES,OFFSETS,conditions,plan as source

SETS = dict(fit=('train',806004,60),tune=('train',807000,36),test=('test',808008,120))
LIMIT = 192*1024**2
SIGNS = (0,1,-1)
META = ('decision','early','verified','reference','ref_distance')
WIDTH = len(META)+len(FIELDS)


def design(split,seed,name):
    _,start,n = SETS[split]
    i = seed-start
    if not 0<=i<n:
        raise ValueError('bad seed')
    if split=='test':
        return SIZES[i%4],OFFSETS[(i//4)%3]
    rng = np.random.default_rng(int(signature(['scan',seed,name])[:16],16))
    return float(rng.uniform(10.,65.)),float(rng.choice(OFFSETS))


def sample(scene,source,selected,truth,onset,amount):
    """Replay each sign with its own optical association. No state-time tag."""
    output = {}
    pulse = source['pulse']
    for i,(t,arrival) in selected.items():
        j = truth[i]
        p,v = source['point'][j],source['velocity'][j]
        d = source['axis'][j]*amount*(pulse[j]>=onset)
        output[i] = Fix(t,arrival,triple(p),.6,triple(v)),{s:triple(p+s*d) for s in SIGNS}
    agents = {s:PathMonitor() for s in SIGNS}
    results = {s:[] for s in SIGNS}
    camera = SharedCamera()
    frames = iter(sorted(scene[5],key=lambda x:x[0]))
    frame = next(frames,None)
    for now,i in timeline(scene,output,np.zeros(len(scene[7]),bool),1):
        if now>scene[2][0]['t']+16.:
            break
        while frame and frame[0]<=now:
            camera.add(frame[1],frame[0])
            frame = next(frames,None)
        camera.cache.clear()
        fix,points = output[i]
        for sign,agent in agents.items():
            row = agent.push(replace(fix,point=points[sign]),camera,now)
            prefix = candidates(agent.buffer,agent.rays)
            ref = row['path_checks'].get('path_level',0.)
            if not prefix and not ref:
                continue
            # Identity, actual onset and first detector output are evaluation
            # fields. They are never exposed to the candidate estimator.
            verified = score(scene,[dict(row,t=scene[2][0]['t']+7.,alert=True)],
                             'clean',0)['identity']=='verified'
            meta = [now-onset,pulse[truth[i]]<onset,verified,bool(ref),ref]
            if not prefix:
                results[sign].append(meta+[0.]*len(FIELDS))
            for x in prefix:
                results[sign].append(meta+[x[k] for k in FIELDS])
    return [np.array(results[s],dtype='<f4').reshape(-1,WIDTH) for s in SIGNS]


def plan():
    return dict(source(),**{m:sha256(Path(__file__).with_name(m+'.py').read_bytes().replace(
        b'\r\n',b'\n')).hexdigest() for m in ('split_scan','split_scan_trials','age_bridge')})


def encode(seed,batch):
    offsets = np.array([len(a) for a in batch],dtype='<u2')
    data = np.concatenate(batch)
    if offsets.sum()!=len(data) or not np.isfinite(data).all():
        raise ValueError('invalid event archive')
    raw = offsets.tobytes()+data.tobytes()
    return gzip.compress(seed.to_bytes(8,'little')+sha256(raw).digest()+raw,compresslevel=3,mtime=0)


def decode(path,seed,role):
    blob = gzip.decompress(path.read_bytes())
    if blob[:8]!=seed.to_bytes(8,'little') or sha256(blob[40:]).digest()!=blob[8:40]:
        raise ValueError('corrupt scan file')
    count = len(clips(role))*len(CASES)*len(SIGNS)
    offsets = np.frombuffer(blob,dtype='<u2',offset=40,count=count)
    records = np.frombuffer(blob,dtype='<f4',offset=40+count*2).reshape(-1,WIDTH)
    if offsets.sum()!=len(records) or not np.isfinite(records).all():
        raise ValueError('incomplete event archive')
    return np.split(records,np.cumsum(offsets)[:-1].astype(int))


def read(folder,split):
    if json.loads((folder/'design.json').read_text())!=plan():
        raise ValueError('different experiment')
    role,start,n = SETS[split]
    for seed in range(start,start+n):
        batch = iter(decode(folder/f'{seed}.gz',seed,role))
        for name in clips(role):
            size,offset = design(split,seed,name)
            for case in CASES:
                yield dict(seed=seed,name=name,case=case,size=size,offset=offset,
                           arms={s:next(batch) for s in SIGNS})


def run(cache,folder,deadline):
    folder.mkdir(exist_ok=True,parents=True)
    with exclusive(folder):
        manifest = folder/'design.json'
        if manifest.exists() and json.loads(manifest.read_text())!=plan():
            raise ValueError('changed study')
        if not manifest.exists():
            save(manifest,plan())
        fleet = Fleet()
        size = sum(p.stat().st_size for p in folder.glob('*.gz'))
        def stop():
            return time.time()>=deadline or (folder/'STOP').exists() or (folder.parent/'STOP').exists()
        for split,(role,start,n) in SETS.items():
            for seed in range(start,start+n):
                path = folder/f'{seed}.gz'
                if stop() or shutil.disk_usage(folder).free<12*1024**3:
                    return
                if path.exists():
                    decode(path,seed,role)
                    continue
                batch = []
                for name in clips(role):
                    size_m,offset = design(split,seed,name)
                    scene = draw(name,seed,cache,fleet)
                    for c,(case,switch,data,selected,truth,_) in enumerate(conditions(scene,name,seed)):
                        if stop():
                            return
                        if case!=CASES[c]:
                            raise ValueError('wrong case order')
                        batch.extend(sample(scene,data,selected,truth,switch+offset,size_m))
                blob = encode(seed,batch)
                if stop() or size+len(blob)>LIMIT:
                    return
                tmp = path.with_suffix('.part')
                tmp.write_bytes(blob)
                decode(tmp,seed,role)
                tmp.replace(path)
                size += len(blob)
                print(split,seed,size,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('deadline must be within ten hours')
    run(a.cache,a.folder,a.until.timestamp())
