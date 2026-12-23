"""Long single-target development controls for the 8+6 bearing difference."""
import argparse
from datetime import datetime
from itertools import product
from pathlib import Path

import numpy as np

from flight import Fleet,sample
from . import local_replay
from .block_contrast import N,RULES,decide
from .control_exposure import draw,stream
from .joint_controls import contiguous
from .pass_protocol import design as base,fingerprint_file
from .recordings import MODELS
from .reserve_protocol import PROJECT,identifier
from .stress_noise import circuit

MODES = ('nominal','larger','quick','slow','persistent_optics','combined',
         'delay','both','switch','quick6','middle6','timed_quick6')
REPEATS = 30
TAG = 'KDAB-dev-block889-v1'


def design():
    tasks = [dict(actor=a,repeat=i,profile=p) for i,a,p in product(range(REPEATS),MODELS,MODES)]
    code = base('joint5')['code']
    for name in ('block_controls','block_contrast','control_exposure','joint_controls',
                 'gap_evidence','startup_controls','stress_noise'):
        path = 'airwatch/'+name+'.py'
        code[path] = fingerprint_file(PROJECT/path)
    return dict(experiment='block889',namespace=TAG,split='development',
                code=code,methods={k:list(v) for k,v in RULES.items()},
                tasks=identifier(tasks),profiles=list(MODES),repeats=REPEATS),tasks


def packets(fleet,actor,repeat,profile):
    if profile in ('switch','quick6','middle6','timed_quick6'):
        # Reuse the development simulator with disjoint identifiers.
        yield from circuit(fleet,actor,repeat+889000,profile)
        return
    seed = int(identifier([TAG,actor,repeat])[:16],16)
    z = draw(np.random.default_rng(seed),fleet.info[actor]['period'])
    def position(t):
        return sample(fleet.tracks[actor],t)[:,:3]
    p,m = dict(delay=('nominal','delayed'),both=('combined','both')).get(profile,(profile,'steady'))
    yield from stream(position,z,p,m)


def replay(data,chunk=480):
    n = len(data)
    seen = np.zeros(n,bool)
    votes = {m:seen.copy() for m in RULES}
    for left,right in contiguous(data):
        for j in range(left,right,chunk):
            start,end = max(left,j-N-1),min(j+chunk,right)
            if end-start<N+2:
                continue
            block = data[start:end]
            t = np.array([p.stamp for p in block])
            rays = np.array([p.observation['ray_enu'] for p in block])
            points = np.array([p.point for p in block])-block[0].observation['eye_enu']
            _,ok,calls = decide(t,rays,points[None,:,:])
            seen[j:end] = ok[j-start:]
            for k in votes:
                votes[k][j:end] = calls[k][0,j-start:]
    return seen,votes


def evaluate(fleet,spec):
    data = list(packets(fleet,**spec))
    ready,votes = replay(data)
    t = np.array([p.available for p in data])
    rows = {}
    for k,v in votes.items():
        if np.any(v & ~ready) or np.any(v[1:] & v[:-1]):
            raise ValueError('invalid peak')
        hits = t[v]
        rows[k] = dict(peaks=len(hits),clusters=int((np.diff(hits,prepend=-1.e6)>10.).sum()))
    return dict(packets=len(data),eligible=int(ready.sum()),methods=rows)


def validate(spec,obj):
    n = 5*(600 if spec['actor'] in ('C172P','DA42','DA62') else 960)
    expected = n-(N+1) if spec['profile']!='both' else n-(N+6)*(n//100)
    if obj['packets']!=n or obj['eligible']!=expected or set(obj['methods'])!=set(RULES):
        raise ValueError('incomplete exposures')
    last = expected
    for k in RULES:
        a = obj['methods'][k]
        p,c = a['peaks'],a['clusters']
        if (type(p) is not int or type(c) is not int or bool(p)!=bool(c)
                or not 0<=c<=p<=expected or k.startswith('robust') and p>last):
            raise ValueError('inconsistent peak counts')
        if k.startswith('robust'):
            last = p


def run(folder,until):
    plan,tasks = design()
    fleet = Fleet()
    return local_replay.run(folder,until,plan,tasks,lambda s:evaluate(fleet,s),validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.folder,a.until)
