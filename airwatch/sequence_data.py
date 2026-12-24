"""Generate dense causal 1 Hz windows. Keep scoring metadata outside the observation vector."""
import argparse
from dataclasses import replace
import gzip
import json
from math import hypot
from pathlib import Path

from flight import Fleet
from .freshness_trials import clips,draw,score,timeline,SharedCamera
from .latency_bank import BiasMonitor,FEATURES,SHIFTS,histories,features
from .transfer_data import amplitudes,held,rescale

SPLITS = {'train':(765000,32),'calibrate':(766000,48),'test':(767000,48),'stress':(768000,24)}
PRIMARY = ('ordinary','hidden','recovery','drift','partial','rough','gap','age_only')
STRESS = ('hidden','recovery','hidden_prior','hidden_later','recovery_prior','recovery_later',
          'speed','random_age')
WINDOW = 5
CHANNELS = ('velocity_error','dt','speed','velocity_change','age','bearing_error')
SCHEMA = (*FEATURES,*(f'{field}_{i}' for i in range(WINDOW) for field in CHANNELS))


def observe(agent,row,ages):
    """Use a fixed five-fix suffix and the existing proposal. Discard discontinuous rays."""
    x = features(agent,row,ages)
    fixes = list(agent.buffer)[-WINDOW:]
    if len(fixes)!=WINDOW:
        raise ValueError('short proposal window')
    key = fixes[-1][1]
    linked = key is not None
    values = []
    for j in range(WINDOW-1,-1,-1):
        f,link,offset = fixes[j]
        linked = linked and link==key
        speed = hypot(*f.speed)
        innovation,dt,dv = 0.,0.,0.
        if j:
            old = fixes[j-1][0]
            dt = f.t-old.t
            dv = speed-hypot(*old.speed)
            mid = [(a+b)/2. for a,b in zip(f.speed,old.speed)]
            norm = hypot(*mid)
            if norm<1.:
                raise ValueError('no along-track direction')
            innovation = sum((a-b)*v/norm for a,b,v in zip(f.point,old.point,mid))-norm*dt
        values.append([innovation,dt,speed,dv,ages[f.t],offset if linked else None])
    return x+[round(float(v),5) if v is not None else None for item in reversed(values) for v in item]


def replay(scene,onset,packets,repeats,shifts,baseline=None):
    camera = SharedCamera()
    frames = iter(sorted(scene[5],key=lambda x:x[0]))
    frame = next(frames,None)
    agents = {k:BiasMonitor() for k in SHIFTS[:len(shifts)]}
    rows = {s:[] for s in agents}
    age = {f.t:float(scene[7][i]-f.t) for i,(f,_) in packets.items()}
    post = {f.t:int(scene[7][i]>=onset) for i,(f,_) in packets.items()}
    start = scene[2][0]['t']
    for now,i in timeline(scene,packets,repeats,1):
        if now>start+16.:
            break
        while frame and frame[0]<=now:
            camera.add(frame[1],frame[0])
            frame = next(frames,None)
        camera.cache.clear()
        f,states = packets[i]
        for k,agent in agents.items():
            event = agent.push(replace(f,point=states[k]),camera,now)
            m = event['change']
            if not m:
                continue
            x = observe(agent,event,age)
            # Only downstream scoring uses time relative to injection, true support or link labels.
            status = 'absent'
            if m['image_component_m'] is not None:
                status = score(scene,[dict(event,t=start+7.,alert=True)],'clean',0)['identity']
            n = sum(post[u.t] for u,_,_ in agent.buffer)
            if baseline is not None:
                baseline.setdefault(k,[]).append(bool(event['image_checked']))
            rows[k].append([round(now-onset,6),n,status,x])
    return {str(s):rows[k] for k,s in zip(agents,shifts,strict=True)}


def design(role):
    return STRESS if role=='stress' else PRIMARY


def names(role):
    return sorted(n for n in clips() if held(n)==(role in ('test','stress')))


def sizes(role,seed,name):
    if role=='train':
        return amplitudes('continuous',seed,name)
    if role=='calibrate':
        return (0,)
    if role=='test':
        return SHIFTS
    return (0,18,-18,42,-42)


def generate(cache,role,seed):
    fleet = Fleet()
    for name in names(role):
        scene = draw(name,seed,cache,fleet)
        shifts = sizes(role,seed,name)
        for p,start,_,packets,repeats in histories(scene,seed,name):
            for suffix,delta in [('',0.),('_prior',-2.),('_later',2.)]:
                if p+suffix not in design(role):
                    continue
                onset = start+delta
                data = packets if role=='calibrate' else rescale(scene,packets,onset,shifts,extend=delta<0.)
                yield dict(seed=seed,clip=name,profile=p+suffix,
                           rows=replay(scene,onset,data,repeats,shifts))


def records(folder,role):
    first,count = SPLITS[role]
    expected = {(c,p) for c in names(role) for p in design(role)}
    for seed in range(first,first+count):
        seen = set()
        with gzip.open(folder/f'{seed}.gz','rt',encoding='utf8') as stream:
            for line in stream:
                r = json.loads(line)
                key = r['clip'],r['profile']
                if key not in expected or key in seen or r['seed']!=seed:
                    raise ValueError('invalid sequence record')
                if set(map(float,r['rows']))!=set(sizes(role,seed,r['clip'])):
                    raise ValueError('wrong shift values')
                seen.add(key)
                yield r
        if seen!=expected:
            raise ValueError('incomplete seed')


def write(cache,out,role):
    out.mkdir(parents=True,exist_ok=True)
    first,count = SPLITS[role]
    for seed in range(first,first+count):
        path = out/f'{seed}.gz'
        if path.exists():
            continue
        temp = path.with_suffix('.part')
        with gzip.open(temp,'wt',encoding='utf8',compresslevel=2) as f:
            for r in generate(cache,role,seed):
                f.write(json.dumps(r,separators=(',',':'),allow_nan=False)+'\n')
        temp.rename(path)
        print('Completed',seed,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--roles',nargs='+',choices=SPLITS,default=list(SPLITS))
    args = p.parse_args()
    for split in args.roles:
        write(args.cache,args.out,split)
