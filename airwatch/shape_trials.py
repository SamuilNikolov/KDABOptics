"""Local dynamic spatial errors. Score against the current payload and prior extrema."""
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
from .rebound import FEATURES,POLICIES,prefixes
from .rebound_cache import schema
from .rebound_trials import SIGNS,clips,observed,scenarios,splice

SETS = dict(dev=('train',825000,48),test=('test',826008,120))
CASES = ('ordinary','sustained','grow2','grow5','brief','reverse','drift','outage','recurrent')
META = ('decision','pulse','verified','reference','ref_distance','current','low','high')
WIDTH = len(META)+len(FEATURES)*len(POLICIES)


def profile(t,case):
    if case not in CASES or not np.isfinite(t).all():
        raise ValueError('invalid shape')
    if case in ('grow2','grow5','drift','outage','recurrent'):
        return np.clip(t/(2. if case=='grow2' else 5.),0.,1.)
    if case=='brief':
        return ((t>=0.) & (t<3.)).astype(float)
    if case=='reverse':
        return np.where(t<0.,0.,np.where(t<3.,1.,-1.))
    return (t>=0.).astype(float)


def design(split,seed,name):
    role,start,n = SETS[split]
    if not start<=seed<start+n or name not in clips(role):
        raise ValueError('outside study')
    rng = np.random.default_rng(int(signature(['shape',seed,name])[:16],16))
    return rng.uniform(10.,65.),rng.uniform(-3.,3.)


def histories(scene,name,seed):
    inputs = {k:(t,src,keep,lookup) for k,t,src,keep,lookup in scenarios(scene,name,seed)}
    switch,base,keep,lookup = inputs['ordinary']
    age = inputs['sustained'][1]
    dt = base['pulse']-switch
    mask = (dt>=0.) & (dt<7.5) & (dt%3.<1.5)
    inputs['recurrent'] = switch,splice(base,age,mask),keep,lookup
    for case in CASES:
        yield case,*inputs.get(case,inputs['ordinary'])


def pack(meta,linked):
    """Run only the optical columns through the estimator."""
    out = np.zeros((len(meta),WIDTH),dtype='<f4')
    if not len(meta):
        return out
    out[:,:len(META)] = meta
    keep = out[:,META.index('reference')]>0.
    for i,values in prefixes(np.asarray(linked,float)):
        out[i,len(META):] = values.ravel()
        keep[i] = True
    return out[keep]


def sample(scene,source,selected,truth,onset,amount,case):
    zero = scene[2][0]['t']
    output = {}
    dt = source['pulse']-onset
    shift = amount*profile(dt,case)
    for i,(epoch,arrival) in selected.items():
        j = truth[i]
        p,v = source['point'][j],source['velocity'][j]
        d = source['axis'][j]*shift[j]
        output[i] = Fix(epoch,arrival,triple(p),.6,triple(v)),{s:triple(p+s*d) for s in SIGNS}
    agents = {s:PathMonitor() for s in SIGNS}
    fields = {s:([],[]) for s in SIGNS}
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
        j = truth[i]
        for sign,agent in agents.items():
            row = agent.push(replace(fix,point=points[sign]),camera,now)
            ref = row['path_checks'].get('path_level',0.)
            x = observed(agent,zero)
            if not (x[0] or ref):
                continue
            verified = score(scene,[dict(row,t=zero+7.,alert=True)],'clean',0)['identity']=='verified'
            # Ground truth is attached only after association. Historical
            # extrema cover generated source states up to this payload.
            past = sign*shift[:j+1]
            meta,linked = fields[sign]
            meta.append([now-onset,dt[j],verified,bool(ref),ref,past[-1],
                         past.min(initial=0.),past.max(initial=0.)])
            linked.append(x)
    return [pack(*fields[s]) for s in SIGNS]


def plan():
    return dict(schema(),shape=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest(),cases=list(CASES))


def encode(seed,batch):
    lengths = np.array(list(map(len,batch)),dtype='<u2')
    a = np.concatenate(batch)
    if a.shape!=(int(lengths.sum()),WIDTH) or not np.isfinite(a).all():
        raise ValueError('invalid cache dimensions')
    raw = lengths.tobytes()+a.astype('<f4').tobytes()
    return gzip.compress(seed.to_bytes(8,'little')+sha256(raw).digest()+raw,
                         compresslevel=2,mtime=0)


def unpack(path,seed,role):
    blob = gzip.decompress(path.read_bytes())
    raw = blob[40:]
    if blob[:8]!=seed.to_bytes(8,'little') or sha256(raw).digest()!=blob[8:40]:
        raise ValueError('corrupt cache')
    n = len(clips(role))*len(CASES)*len(SIGNS)
    lengths = np.frombuffer(raw,dtype='<u2',count=n)
    a = np.frombuffer(raw,dtype='<f4',offset=n*2).reshape(-1,WIDTH)
    if lengths.sum()!=len(a) or not np.isfinite(a).all():
        raise ValueError('incomplete cache')
    return lengths,a


def data(folder,split):
    if json.loads((folder/'design.json').read_text())!=plan():
        raise ValueError('changed study')
    role,start,n = SETS[split]
    parts = [unpack(folder/f'{i}.gz',i,role) for i in range(start,start+n)]
    ns,rows = (np.concatenate(items) for items in zip(*parts,strict=True))
    x = rows[:,len(META):].reshape(-1,len(POLICIES),len(FEATURES)).astype(float)
    return rows[:,:len(META)],x,ns.astype(int)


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
                    for case,switch,src,keep,lookup in histories(scene,name,seed):
                        if stop():
                            return
                        batch.extend(sample(scene,src,keep,lookup,switch+offset,size,case))
                blob = encode(seed,batch)
                if stop() or total+len(blob)>96*1024**2:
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
