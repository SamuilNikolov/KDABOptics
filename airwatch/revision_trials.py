"""Paired 1 Hz fixed-split refinement and conditional interval experiments."""
import argparse
from dataclasses import replace
import gzip
import json
from pathlib import Path

import numpy as np

from flight import Fleet
from .freshness import Fix,triple
from .freshness_trials import SharedCamera,draw,score,signature,timeline
from .position_bridge import dispatch
from .position_trials import schedules
from .ray_path_trials import views
from .track_revision import TrackRevision,HORIZONS

SPLITS = dict(train=(783000,27),calibrate=(784008,36),test=(785007,72),fixed=(786006,54))
NORMAL = ('stable','step','recovery')
CHALLENGE = ('burst','shared','dense','noise','velocity','late')
SIZES = (15,25,60)


def magnitude(role,name,seed):
    if role=='fixed':
        return SIZES[seed%3]
    rng = np.random.default_rng(int(signature(['refinement',name,seed])[:16],16))
    return round(float(rng.uniform(10.,55.)),3)


def cases(role):
    return NORMAL if role in ('train','calibrate') else NORMAL+CHALLENGE


def clips(role):
    return views('test' if role in ('test','fixed') else role)


def sample(scene,source,selected,truth,onset,amount,case,seed,name,*,factory=TrackRevision,
           audit=None):
    rng = np.random.default_rng(int(signature(['state_residual',seed,name])[:16],16))
    extra = rng.normal(0.,.15,len(source['pulse']))
    bias = rng.choice([-2.,2.])
    velocity = source['velocity']
    output = {}
    for i,(t,arrival) in selected.items():
        j = truth[i]
        active = source['pulse'][j]>=onset
        p,v = source['point'][j].copy(),velocity[j].copy()
        if case=='noise':
            # First-order extra signed state-time error, not delivery latency.
            p += extra[j]*v
        elif case=='velocity':
            v += bias*source['axis'][j]
        elif case=='late':
            # The main and side clocks agree but the state gets older.
            # No clock input carries this extra 320 ms of state age.
            if source['pulse'][j]>=scene[2][0]['t']+7.:
                p -= .32*v
        d = source['axis'][j]*amount*active
        output[i] = Fix(t,arrival,triple(p),.6,triple(v)),{0:triple(p),1:triple(p+d),-1:triple(p-d)}
    agents = {sign:factory() for sign in (0,1,-1)}
    results = {str(sign):None for sign in agents}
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
        fix,states = output[i]
        for sign,agent in agents.items():
            if agent.closed:
                continue
            row = agent.push(replace(fix,point=states[sign]),camera,now)
            if agent.initial is None or results[str(sign)] is not None:
                continue
            test = dict(row,t=scene[2][0]['t']+7.,alert=True)
            results[str(sign)] = dict(
                early=bool(source['pulse'][truth[i]]<onset),
                verified=score(scene,[test],'clean',0)['identity']=='verified',
                delay=now-onset,first=agent.initial)
    for sign,agent in agents.items():
        if results[str(sign)]:
            results[str(sign)]['updates'] = [agent.at(h) for h in HORIZONS]
            if audit is not None:
                results[str(sign)]['audit'] = audit(agent)
    return results


def trial(scene,name,seed,role):
    size = magnitude(role,name,seed)
    inputs = [c for c in cases(role) if c not in ('noise','velocity','late')]
    for c,start,source,events,truth in schedules(scene,name,seed,inputs):
        selected,_,_,_ = dispatch(scene,events,'key_carry')
        profiles = [c]
        if c=='step' and role in ('test','fixed'):
            profiles.extend(['noise','velocity','late'])
        for profile in profiles:
            arms = sample(scene,source,selected,truth,start,size,profile,seed,name)
            yield dict(seed=seed,name=name,case=profile,role=role,size=size,arms=arms)


def run(cache,folder,role):
    directory = folder/role
    directory.mkdir(parents=True,exist_ok=True)
    fleet = Fleet()
    start,count = SPLITS[role]
    for seed in range(start,start+count):
        path = directory/f'{seed}.gz'
        if path.exists():
            continue
        tmp = path.with_suffix('.part')
        with gzip.open(tmp,'wt',encoding='utf8',compresslevel=2) as f:
            for name in clips(role):
                for row in trial(draw(name,seed,cache,fleet),name,seed,role):
                    f.write(json.dumps(row,allow_nan=False,separators=(',',':'))+'\n')
        tmp.rename(path)
        print(role,seed,flush=True)


def read(folder,role):
    start,count = SPLITS[role]
    for seed in range(start,start+count):
        expected = {(name,c) for name in clips(role) for c in cases(role)}
        with gzip.open(folder/role/f'{seed}.gz','rt',encoding='utf8') as f:
            for row in map(json.loads,f):
                expected.remove((row['name'],row['case']))
                if (row['role']!=role or row['seed']!=seed or set(row['arms'])!={'0','1','-1'}
                        or row['size']!=magnitude(role,row['name'],seed)):
                    raise ValueError('unpaired size or trial')
                yield row
        if expected:
            raise ValueError('incomplete timing seed')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--roles',nargs='+',choices=SPLITS,default=list(SPLITS))
    a = p.parse_args()
    for role in a.roles:
        run(a.cache,a.folder,role)
