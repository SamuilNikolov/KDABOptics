"""Development circuits with changing error scale, including independent error replacement."""
import argparse
from dataclasses import replace
from datetime import datetime
from itertools import product
from pathlib import Path

import numpy as np

from flight import Fleet,sample
from . import adaptive_controls as previous,local_replay
from .joint_controls import contiguous
from .pass_measurements import correlated
from .pass_protocol import fingerprint_file
from .recordings import MODELS
from .reserve_protocol import PROJECT,identifier
from .scale_changes import LIMITS,BRANCHES,METHODS,compare

PROFILES = ('nominal','switch','middle6','tail6','sudden6','both','combined','delay',
            'reset3','reset6','reset_switch')
TAG = 'KDAB-dev-scale897-v1'
REPEATS = 36


def design():
    original,_ = previous.design()
    code = original['code']
    for name in ('scale_changes','scale_controls'):
        path = 'airwatch/'+name+'.py'
        code[path] = fingerprint_file(PROJECT/path)
    jobs = [dict(actor=a,repeat=i,profile=p) for i,a,p in product(range(REPEATS),MODELS,PROFILES)]
    return dict(experiment='scale897',namespace=TAG,split='development',code=code,
                profiles=list(PROFILES),methods=list(METHODS),repeats=REPEATS,tasks=identifier(jobs)),jobs


def packets(fleet,actor,repeat,profile):
    if profile not in PROFILES:
        raise ValueError('unknown control profile')
    if not profile.startswith('reset'):
        yield from previous.packets(fleet,actor,repeat+6000,profile)
        return
    data = list(previous.packets(fleet,actor,repeat+6000,'nominal'))
    t = np.array([p.stamp for p in data])
    pos = sample(fleet.tracks[actor],t)[:,:3]
    noise = np.array([p.point for p in data])-pos
    rng = np.random.default_rng(int(identifier([TAG,actor,repeat])[:16],16))
    alternate = 3.*correlated(t,rng.normal(size=pos.shape),.9)
    switch = (t%60)>=30.
    secondary = np.where(switch[:,None],alternate,noise)
    sigma = dict(reset3=1.,reset6=2.,reset_switch=1.+switch[:,None])[profile]
    for p,x in zip(data,pos+secondary*sigma,strict=True):
        yield replace(p,point=x)


def replay(data,chunk=416):
    n = len(data)
    paired = np.zeros(n,bool)
    jumps = {k:paired.copy() for k in LIMITS}
    peaks = {k:paired.copy() for k in BRANCHES}
    level = paired.copy()
    for left,right in contiguous(data):
        for j in range(left,right,chunk):
            a,b = max(left,j-96),min(right,j+chunk)
            if b-a<16:
                raise ValueError('unsupported short history in full circuits')
            items = data[a:b]
            t = np.array([p.stamp for p in items])
            rays = np.array([p.observation['ray_enu'] for p in items])
            x = np.array([p.point for p in items])-items[0].observation['eye_enu']
            obs,l,keep,_,_,flags = compare(t,rays,x[None])
            paired[j:b] = obs['valid'][j-a:]
            level[j:b] = l[0,j-a:]
            for k,v in keep.items():
                jumps[k][j:b] = v[0,j-a:]
            for k,v in flags.items():
                peaks[k][j:b] = v[0,j-a:]
    return paired,level,jumps,peaks


def summarize(data,paired,level,jumps,peaks):
    clock = np.array([p.available for p in data])
    out = {}
    for k,jump in jumps.items():
        for b,peak in peaks.items():
            active = jump|level|peak
            if np.any(active&~paired):
                raise ValueError('unsupported response')
            start = active&~np.r_[False,active[:-1]]
            instants = clock[start]
            out[k+'_'+b] = dict(starts=int(start.sum()),active=int(active.sum()),
                jumps=int((start&jump).sum()),levels=int((start&~jump&level).sum()),
                blocks=int((start&~jump&~level).sum()),clusters=int((np.diff(instants,prepend=-1.e6)>10.).sum()))
    return dict(packets=len(data),paired=int(paired.sum()),methods=out)


def evaluate(fleet,spec):
    data = list(packets(fleet,**spec))
    return summarize(data,*replay(data))


def validate(spec,r):
    n = 4800 if spec['actor'] in ('A320neo','B739') else 3000
    if (r['packets']!=n or r['paired']!=(n*9//10 if spec['profile']=='both' else n-5)
            or set(r['methods'])!=set(METHODS)):
        raise ValueError('incorrect control coverage')
    methods = r['methods']
    for x in methods.values():
        if (any(type(v)!=int or v<0 for v in x.values()) or not x['clusters']<=x['starts']<=x['active']<=r['paired']
                or x['starts']!=x['jumps']+x['levels']+x['blocks'] or bool(x['active'])!=bool(x['clusters'])):
            raise ValueError('invalid episodes')
    for b in BRANCHES:
        for a,c in (('guard12','guard10'),('guard10','guard8'),('guard8','original'),
                    ('guard12','fixed12'),('fixed15','fixed12'),('fixed12','original')):
            if methods[a+'_'+b]['active']>methods[c+'_'+b]['active']:
                raise ValueError('inconsistent severity ordering')
        for k in LIMITS:
            if methods[k+'_'+b]['active']<methods[k+'_none']['active']:
                raise ValueError('addition suppressed an alert')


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
