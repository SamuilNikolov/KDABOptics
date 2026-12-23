"""Paired release controls across entire synthetic circuits with fresh sensor histories."""
import argparse
from datetime import datetime
from itertools import product
from pathlib import Path

import numpy as np

from flight import Fleet
from . import scale_controls,local_replay
from .joint_controls import contiguous
from .pass_protocol import fingerprint_file
from .recordings import MODELS
from .release_gate import METHODS,RULES,evidence,release
from .reserve_protocol import PROJECT,identifier

PROFILES = (*scale_controls.PROFILES,'quick','larger','slow','persistent_optics')
REPEATS = 40
OFFSET = 20000


def design():
    original,_ = scale_controls.design()
    code = original['code']
    for name in ('release_gate','onset_refit','gate_controls'):
        path = 'airwatch/'+name+'.py'
        code[path] = fingerprint_file(PROJECT/path)
    jobs = [dict(actor=a,repeat=i,profile=p) for i,a,p in product(range(REPEATS),MODELS,PROFILES)]
    return dict(experiment='gate901',offset=OFFSET,split='development',code=code,
        profiles=list(PROFILES),methods=list(METHODS),rules={k:list(v) for k,v in RULES.items()},
        repeats=REPEATS,tasks=identifier(jobs)),jobs


def packets(fleet,actor,repeat,profile):
    if profile in scale_controls.PROFILES:
        yield from scale_controls.packets(fleet,actor,repeat+OFFSET,profile)
    elif profile in PROFILES:
        yield from scale_controls.previous.packets(fleet,actor,repeat+OFFSET+6000,profile)
    else:
        raise ValueError('unknown scenario')


def replay(data,methods=METHODS,chunk=416):
    paired = np.zeros(len(data),bool)
    codes = {k:np.zeros(len(data),np.int8) for k in methods}
    for left,right in contiguous(data):
        for j in range(left,right,chunk):
            a,b = max(left,j-96),min(right,j+chunk)
            if b-a<16:
                raise ValueError('unexpected control segment')
            rows = data[a:b]
            t = np.array([p.stamp for p in rows])
            rays = np.array([p.observation['ray_enu'] for p in rows])
            points = np.array([p.point for p in rows])-rows[0].observation['eye_enu']
            obs = evidence(t,rays,points[None])
            paired[j:b] = obs['valid'][j-a:]
            for m in methods:
                codes[m][j:b] = release(obs,m)[0,j-a:]
    return paired,codes


def summarize(data,paired,codes):
    t = np.array([p.available for p in data])
    result = {}
    for m,code in codes.items():
        active = code>0
        if (active&~paired).any():
            raise ValueError('unsupported alert')
        start = active&~np.r_[False,active[:-1]]
        result[m] = dict(starts=int(start.sum()),active=int(active.sum()),
                         clusters=int((np.diff(t[start],prepend=-1.e6)>10.).sum()),
                         **{k:int((start&(code==i)).sum()) for i,k in enumerate(('jumps','levels','blocks'),1)})
    return dict(packets=len(data),paired=int(paired.sum()),methods=result)


def evaluate(fleet,spec):
    data = list(packets(fleet,**spec))
    return summarize(data,*replay(data))


def validate(spec,result):
    n = 4800 if spec['actor'] in ('A320neo','B739') else 3000
    if (result['packets']!=n or result['paired']!=(n*9//10 if spec['profile']=='both' else n-5)
            or set(result['methods'])!=set(METHODS)):
        raise ValueError('unexpected control schedule')
    methods = result['methods']
    for m,r in methods.items():
        base = methods[m.split('_')[0]]
        if (any(type(x)!=int or x<0 for x in r.values()) or not r['clusters']<=r['starts']<=r['active']<=result['paired']
                or bool(r['active'])!=bool(r['clusters']) or r['starts']!=r['jumps']+r['levels']+r['blocks']
                or r['active']>base['active'] or m=='angle60' and r['blocks']
                or m!='angle60' and base['active']<methods['angle60']['active']):
            raise ValueError('invalid exposure counts')


def run(folder,until):
    plan,jobs = design()
    fleet = Fleet()
    return local_replay.run(folder,until,plan,jobs,lambda s:evaluate(fleet,s),validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.folder,a.until)
