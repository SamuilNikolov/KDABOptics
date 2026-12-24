"""Generate paired optical path tests on held aircraft and separate training clips."""
import argparse
from dataclasses import replace
import gzip
import json
from pathlib import Path

import numpy as np

from flight import Fleet
from .freshness_trials import SharedCamera,draw,score,signature,timeline
from .image_trials import perturb
from .ray_path import PathMonitor,FIELDS
from .ray_trials import CASES,SIZES
from .receiver_trials import variants,retime
from .sequence_data import names

SPLITS = {'train':(775002,27),'calibrate':(776001,18),'test':(777000,54),
          'repeat':(778008,54)}
MOVES = ('step','ramp')


def responses(scene,packets,start,shift,frames):
    camera = SharedCamera()
    stream = iter(sorted(frames,key=lambda e:e[0]))
    frame = next(stream,None)
    agent = PathMonitor()
    for now,i in timeline(scene,packets,np.zeros(len(scene[7]),bool),1):
        if now>scene[2][0]['t']+16.:
            break
        while frame and frame[0]<=now:
            camera.add(frame[1],frame[0])
            frame = next(stream,None)
        camera.cache.clear()
        fix,points = packets[i]
        point = tuple(v+shift*(x-v)/25. for x,v in zip(points[25],points[0],strict=True))
        result = agent.push(replace(fix,point=point),camera,now)
        choices = result['candidates'].get('4.4',{})
        if 'motion' not in choices:
            continue
        verified = False
        if result['path'] or result['path_checks']:
            event = dict(result,t=scene[2][0]['t']+7.,alert=True)
            verified = score(scene,[event],'clean',0)['identity']=='verified'
        yield dict(delay=now-start,early=bool(scene[7][i]<start),verified=verified,
                   estimate=choices['motion'],accepted=list(result['path_checks']),
                   x=[result['path'][k] for k in FIELDS] if result['path'] else None)


def move(scene,start,shift,kind):
    if kind=='step':
        return perturb(scene,start,shift)
    if kind!='ramp':
        raise ValueError('unknown movement')
    # Two-second smoothstep centered at the same change. Camera arrivals and
    # the original missing frames, identities and track restarts are unchanged.
    elapsed = np.array([f['t']-start for f in scene[2]])
    u = np.clip(.5+.5*elapsed,0.,1.)
    return perturb(scene,start-1.,(shift*u*u*(3.-2.*u))[:,None])


def size_for(role,seed,name):
    if role=='train':
        rng = np.random.default_rng(int(signature(['path_size',seed,name])[:16],16))
        return round(float(rng.uniform(12.,48.)),3)
    return SIZES[seed%3]


def trial(scene,name,seed,role):
    end = scene[2][0]['t']+16.
    size = size_for(role,seed,name)
    frames = {}
    for case,start,base,truth,events in variants(scene,name,seed,CASES):
        packets,_ = retime(events,'strict',base,truth,end)
        arms = {}
        for sign in (0,1,-1):
            shift = size*sign
            runs = {'original':list(responses(scene,packets,start,shift,scene[5]))}
            if sign:
                for move_type in MOVES:
                    key = start,shift,move_type
                    if key not in frames:
                        frames[key] = move(scene,*key)
                    runs[move_type] = list(responses(scene,packets,start,shift,frames[key]))
                    def motion(rows):
                        return [(r['delay'],r['early'],r['estimate']) for r in rows]
                    if motion(runs['original'])!=motion(runs[move_type]):
                        raise ValueError('movement leaked into motion proposal')
            arms[str(sign)] = runs
        yield dict(seed=seed,name=name,role=role,case=case,size=size,arms=arms)


def views(role):
    return names('test' if role in ('test','repeat') else 'train')


def generate(cache,folder,role):
    start,count = SPLITS[role]
    folder = folder/role
    folder.mkdir(exist_ok=True,parents=True)
    fleet = Fleet()
    for seed in range(start,start+count):
        file = folder/f'{seed}.gz'
        if file.exists():
            continue
        part = file.with_suffix('.part')
        with gzip.open(part,'wt',compresslevel=2,encoding='utf8') as f:
            for name in views(role):
                for r in trial(draw(name,seed,cache,fleet),name,seed,role):
                    f.write(json.dumps(r,allow_nan=False,separators=(',',':'))+'\n')
        part.rename(file)
        print(role,seed,flush=True)


def read(folder,role):
    start,count = SPLITS[role]
    for seed in range(start,start+count):
        expected = {(name,c) for name in views(role) for c in CASES}
        with gzip.open(folder/role/f'{seed}.gz','rt',encoding='utf8') as f:
            for r in map(json.loads,f):
                expected.remove((r['name'],r['case']))
                if (r['seed']!=seed or r['role']!=role or r['size']!=size_for(role,seed,r['name'])
                        or set(r['arms'])!={'0','1','-1'}):
                    raise ValueError('trial pairing mismatch')
                for sign,v in r['arms'].items():
                    if set(v)!=({'original'} if sign=='0' else {'original',*MOVES}):
                        raise ValueError('missing intervention')
                yield r
        if expected:
            raise ValueError('incomplete trial')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--roles',nargs='+',choices=SPLITS,default=list(SPLITS))
    a = p.parse_args()
    for role in a.roles:
        generate(a.cache,a.folder,role)
