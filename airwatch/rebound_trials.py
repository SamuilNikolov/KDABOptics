"""Replay finite and sustained hidden state ages, without measurement timestamps."""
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
from .split_scan_trials import META,SIGNS
from .state_stamp_trials import conditions,plan as source,SIZES,OFFSETS

SETS = dict(dev=('train',821004,72),test=('test',822000,120))
CASES = ('ordinary','temporary','drift','outage','position','jitter','reverse','sustained','recovery')
FIELDS = ('linked','reset','t','x','y','z','vx','vy','vz','exposure','qx','qy','qz','lever')
WIDTH = len(META)+len(FIELDS)
LIMIT = 128*1024**2


def design(split,seed):
    _,first,n = SETS[split]
    i = seed-first
    if not 0<=i<n:
        raise ValueError('invalid seed')
    return SIZES[i%4],OFFSETS[(i//4)%3]


def splice(source,alternate,mask):
    """Switch on the simulator's pulse grid. Keep each payload internally paired."""
    if not np.array_equal(source['pulse'],alternate['pulse']) or mask.shape!=source['pulse'].shape:
        raise ValueError('unaligned sources')
    return dict(pulse=source['pulse'],**{
        k:np.where(mask[:,None],alternate[k],source[k]) for k in ('point','velocity','axis')})


def scenarios(scene,name,seed):
    rng = np.random.default_rng(int(signature(['rebound',name,seed])[:16],16))
    duration = rng.uniform(1.5,4.5)
    variants = {c:(t,data,selected,truth,args[1])
                for c,t,data,selected,truth,args in conditions(scene,name,seed)}
    switch,base,full,truth,normal = variants['baseline']
    old = variants['onset'][1]
    t = base['pulse']
    inside = (t>=switch)&(t<switch+duration)
    # Extra age ends in the same pulse for each source. Retain the speed
    # perturbation or increased jitter *outside* this period as well.
    short = splice(base,old,inside)
    drift = variants['drift'][1]
    velocity = short['velocity']+(drift['velocity']-old['velocity'])
    # Reconstruct the unaged, high-jitter series from the underlying schedule
    # using its noise draws and normal epoch, with the common noise preserved.
    _,noisy,_,_,actual = variants['high_jitter']
    recovery = variants['recovery'][1]
    # The old-age increment is common to onset, recovery and high jitter.
    restored = actual+(normal-variants['onset'][4])*(t>=switch+duration)
    pos = scene[0]
    def vel(u):
        return (pos(u+.05)-pos(u-.05))/.1
    v = vel(restored)
    jitter = dict(pulse=t,point=noisy['point']+(pos(restored)-pos(actual)),
                  velocity=noisy['velocity']+(v-vel(actual)),axis=v/np.linalg.norm(v,axis=1)[:,None])
    for label,data in zip(CASES,(base,short,dict(short,velocity=velocity),short,
                           dict(short,velocity=base['velocity']),jitter,
                           splice(splice(recovery,old,t>=switch),base,inside),old,recovery),strict=True):
        selected = variants['outage'][2] if label=='outage' else full
        yield label,switch,data,selected,truth


def observed(agent,zero):
    """Record one row per release, with no simulator identities or true epochs."""
    b,r = agent.buffer,agent.rays
    if not b or not b[-1][1] or r[-1] is None:
        return [0.]*len(FIELDS)
    f,key,_ = b[-1]
    reset = len(b)<2 or b[-2][1]!=key or r[-2] is None
    t,q,lever = r[-1]
    return [1.,reset,f.t-zero,*(np.asarray(f.point)-key[0][2]),*f.speed,t-zero,*q,lever]


def sample(scene,source,selected,truth,onset,amount):
    zero = scene[2][0]['t']
    output = {}
    for i,(epoch,arrival) in selected.items():
        j = truth[i]
        p,v = source['point'][j],source['velocity'][j]
        d = source['axis'][j]*amount*(source['pulse'][j]>=onset)
        output[i] = Fix(epoch,arrival,triple(p),.6,triple(v)),{s:triple(p+s*d) for s in SIGNS}
    agents = {s:PathMonitor() for s in SIGNS}
    rows = {s:[] for s in SIGNS}
    camera = SharedCamera()
    frames = iter(sorted(scene[5],key=lambda x:x[0]))
    frame = next(frames,None)
    for now,i in timeline(scene,output,np.zeros(len(scene[7]),bool),1):
        if now>zero+16.:
            break
        while frame and frame[0]<=now:
            camera.add(frame[1],frame[0])
            frame = next(frames,None)
        camera.cache.clear()
        fix,points = output[i]
        for s,agent in agents.items():
            row = agent.push(replace(fix,point=points[s]),camera,now)
            ref = row['path_checks'].get('path_level',0.)
            x = observed(agent,zero)
            if not (x[0] or ref):
                continue
            verified = score(scene,[dict(row,t=zero+7.,alert=True)],'clean',0)['identity']=='verified'
            meta = [now-onset,source['pulse'][truth[i]]<onset,verified,bool(ref),ref]
            rows[s].append(meta+x)
    return [np.array(rows[s],dtype='<f8').reshape(-1,WIDTH) for s in SIGNS]


def plan():
    return dict(source(),rebound=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest(),contexts=list(CASES))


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
        raise ValueError('corrupt archive')
    count = len(clips(role))*len(CASES)*len(SIGNS)
    offsets = np.frombuffer(blob,dtype='<u2',offset=40,count=count)
    records = np.frombuffer(blob,dtype='<f8',offset=40+count*2).reshape(-1,WIDTH)
    if offsets.sum()!=len(records) or not np.isfinite(records).all():
        raise ValueError('incomplete event archive')
    return np.split(records,np.cumsum(offsets)[:-1].astype(int))


def read(folder,split):
    if json.loads((folder/'design.json').read_text())!=plan():
        raise ValueError('incompatible trial')
    role,start,n = SETS[split]
    for seed in range(start,start+n):
        batch = iter(decode(folder/f'{seed}.gz',seed,role))
        size,offset = design(split,seed)
        for name in clips(role):
            for case in CASES:
                yield dict(seed=seed,name=name,case=case,size=size,offset=offset,
                           arms={s:next(batch) for s in SIGNS})


def run(cache,folder,deadline):
    folder.mkdir(exist_ok=True,parents=True)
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
                    decode(path,seed,role)
                    continue
                batch = []
                size,offset = design(split,seed)
                for name in clips(role):
                    scene = draw(name,seed,cache,fleet)
                    for expected,fields in zip(CASES,scenarios(scene,name,seed),strict=True):
                        if stop():
                            return
                        label,switch,data,selected,truth = fields
                        if label!=expected:
                            raise ValueError('wrong timing condition')
                        batch.extend(sample(scene,data,selected,truth,switch+offset,size))
                blob = encode(seed,batch)
                if stop() or total+len(blob)>LIMIT:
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
