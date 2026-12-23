"""Development controls for the combined Angle60, block and covariance-screened decisions."""
import argparse
from dataclasses import replace
from datetime import datetime
from itertools import product
from pathlib import Path

import numpy as np

from flight import Fleet,sample
from . import block_controls,local_replay
from .adaptive_contrast import METHODS,VARIANTS,predict
from .angle_floor import decisions
from .block_contrast import N
from .control_exposure import draw,stream
from .joint_controls import contiguous
from .pass_protocol import fingerprint_file
from .recordings import MODELS
from .reserve_protocol import PROJECT,identifier
from .stress_noise import transform

PROFILES = (*block_controls.MODES,'sudden6','tail6','soft6')
ALL = ('angle60',*METHODS)
REPEATS = 30
TAG = 'KDAB-dev-adaptive892-v1'


def design():
    source,_ = block_controls.design()
    tasks = [dict(actor=a,repeat=i,profile=p) for i,a,p in product(range(REPEATS),MODELS,PROFILES)]
    code = source['code']
    for name in ('adaptive_contrast','adaptive_controls','angle_floor','block_controls'):
        path = 'airwatch/'+name+'.py'
        code[path] = fingerprint_file(PROJECT/path)
    return dict(experiment='adaptive892',namespace=TAG,split='development',code=code,
                variants={k:list(v) for k,v in VARIANTS.items()},methods=list(ALL),
                profiles=list(PROFILES),repeats=REPEATS,tasks=identifier(tasks)),tasks


def packets(fleet,actor,repeat,profile):
    if profile in block_controls.MODES:
        yield from block_controls.packets(fleet,actor,repeat+3000,profile)
        return
    if profile not in PROFILES:
        raise ValueError('unexpected controls')
    seed = int(identifier([TAG,actor,repeat])[:16],16)
    z = draw(np.random.default_rng(seed),fleet.info[actor]['period'])
    def position(t):
        return sample(fleet.tracks[actor],t)[:,:3]
    data = list(stream(position,z,'nominal','steady'))
    truth = position(z.t)
    noise = np.array([p.point for p in data])-truth
    if profile=='sudden6':
        # Abrupt switch between 3 m, rho=.4 and 6 m, rho=.65 every 10 s.
        selected = (z.t%20)>=10.
        shift = np.where(selected[:,None],2.*transform(noise,z.t,.65),transform(noise,z.t,.4))
    else:
        # Intermediate correlations absent from the covariance screen.
        shift = 2.*transform(noise,z.t,.8 if profile=='tail6' else .55)
    for p,x in zip(data,truth+shift,strict=True):
        yield replace(p,point=x)


def replay(data,chunk=416):
    n = len(data)
    paired = np.zeros(n,bool)
    eligible = paired.copy()
    active = {k:paired.copy() for k in ALL}
    for left,right in contiguous(data):
        for j in range(left,right,chunk):
            a,b = max(left,j-96),min(right,j+chunk)
            if b-a<6:
                continue
            items = data[a:b]
            t = np.array([p.stamp for p in items])
            r = np.array([p.observation['ray_enu'] for p in items])
            x = np.array([p.point for p in items])-items[0].observation['eye_enu']
            args = t,r,x[None]
            obs,votes = decisions(*args)
            paired[j:b] = obs['valid'][j-a:]
            active['angle60'][j:b] = votes['angle60']['active'][0,j-a:]
            if b-a>=N+2:
                _,ok,flags = predict(*args)
                eligible[j:b] = ok[j-a:]
                for k,v in flags.items():
                    active[k][j:b] = v[0,j-a:]
    return paired,eligible,active


def summarize(data,paired,eligible,active):
    times = np.array([p.available for p in data])
    rows = {}
    for m in ALL:
        level = active['angle60']
        peak = active[m] if m!='angle60' else np.zeros_like(level)
        joint = peak|level
        if np.any(peak&~eligible) or np.any(joint&~paired):
            raise ValueError('indication without evidence')
        starts = joint & ~np.r_[False,joint[:-1]]
        t = times[starts]
        rows[m] = dict(peaks=int(peak.sum()),only=int((peak&~level).sum()),
                       active=int(joint.sum()),starts=int(starts.sum()),
                       extra=int((starts&~level).sum()),
                       clusters=int((np.diff(t,prepend=-1.e6)>10.).sum()))
    return dict(packets=len(data),paired=int(paired.sum()),eligible=int(eligible.sum()),methods=rows)


def evaluate(fleet,spec):
    data = list(packets(fleet,**spec))
    return summarize(data,*replay(data))


def validate(spec,obj):
    n = 5*(600 if spec['actor'] in ('C172P','DA42','DA62') else 960)
    segment = n//100 if spec['profile']=='both' else 1
    observed = n if segment==1 else 95*segment
    if (obj['packets']!=n or obj['paired']!=observed-5*segment
            or obj['eligible']!=observed-(N+1)*segment or set(obj['methods'])!=set(ALL)):
        raise ValueError('invalid coverage')
    rows = obj['methods']
    base = rows['angle60']
    if base['peaks']:
        raise ValueError('unexpected baseline peaks')
    for k,r in rows.items():
        if (any(type(v) is not int or v<0 for v in r.values())
                or r['active']!=base['active']+r['only'] or r['active']>obj['paired']
                or not r['extra']<=r['only']<=r['peaks']<=obj['eligible']
                or not r['clusters']<=r['starts']<=r['active']
                or not r['extra']<=r['starts']<=base['starts']+r['extra']
                or bool(r['active'])!=bool(r['clusters'])):
            raise ValueError('inconsistent branches')
    nested = [('robust45',m) for m in VARIANTS]+[('dual30','plausible14'),('dual30','plausible30'),
              ('strict30','dual30'),('cautious14','plausible14'),('plausible14','best14')]
    nested += [('robust5','robust45'),('robust5','strict5'),('strict5','dual5'),
               ('dual5','dual30'),('strict5','strict30')]
    if any(rows[a][k]>rows[b][k] for a,b in nested for k in ('peaks','only','active')):
        raise ValueError('inconsistent nested responses')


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
