"""Evaluate the online development comparisons on archived, independently measured synthetic pixels."""
import argparse
from datetime import datetime
from itertools import product
import math
from pathlib import Path

import numpy as np

from flight import Fleet
from . import anchor_trial as prior,local_replay
from .block_contrast import N
from .cadence_campaign import ONSET,END,signals
from .change_stream import Reporter
from .gap_evidence import aligned
from .integrity import GATE
from .occlusion_controls import code
from .rate_campaign import protocol
from .reserve_protocol import PROJECT,digest,identifier
from .rolling_contrast import Companion,SCREENED
from .step_replay import verified_clip
from .stress_noise import transform

PROFILES = ('nominal','quick','middle6','slow','switch')
METHODS = ('angle60',*SCREENED)
CASES = ('noisy','delay','radial150','side10','side15','side25','side50','up10','mixed','north25','drift2')


def design(source):
    original = protocol(source,12)
    jobs = [dict(clip=c,seed=i,profile=p) for i,c,p in product(range(12),sorted(original['clips']),PROFILES)]
    files = code()
    for name in ('block_camera','block_contrast','rolling_contrast','change_stream','joint_observer',
                 'joint_change','rapid_scale','anchor_trial','recorded_startup_campaign','recorded_region',
                 'rate_campaign','step_replay','clock_recorded','transverse_region','integrity'):
        path = 'airwatch/'+name+'.py'
        files[path] = digest(PROJECT/path)
    return dict(experiment='block891',split='development',code=files,profiles=list(PROFILES),
                methods=list(METHODS),cases=list(CASES),source=original['source'],
                clips=original['clips'],tasks=identifier(jobs)),jobs


def measurements(fleet,clip,s):
    seed = int(identifier([s['clip'],s['seed'],5,'cadence836'])[:12],16)
    state = list(signals(fleet,clip,5,seed))
    profile = s['profile']
    if profile=='switch':
        state[6] = state[6]*np.where(state[0]>=ONSET,2.,1.)[:,None]
    elif profile!='nominal':
        k,rho = dict(quick=(1.,.4),middle6=(2.,.65),slow=(2.,.975))[profile]
        state[6] = k*transform(state[6],state[1],rho)
    return state


def observe(frames,feed):
    reporter,observer = Reporter(),Companion()
    for p in aligned(frames,feed,5):
        status = 'none'
        if p.observation is not None and p.point is not None:
            status = 'unique' if prior.separation(p.observation,p.point)<=GATE else 'history_only'
        row = reporter.push(p,status)
        result = observer.push(p,reporter,row['peak'],row)
        if result.get('angle60'):
            result['methods']['angle60'] = result['methods'][SCREENED[0]]
        yield p,row,result


def audit(clip,state,case,delta,records):
    frames = clip['optical']
    start = frames[0]['t']
    elapsed,t = state[:2]
    if [p.stamp for p,_,_ in records]!=list(t[:len(records)]):
        raise ValueError('misaligned inputs')
    onset = int(np.searchsorted(elapsed,ONSET))
    target = prior.camera.reference(state,delta,case)
    index = {p.stamp:i for i,(p,_,_) in enumerate(records)}
    output = {m:dict(early=False,first=None) for m in METHODS}
    ready = eligible = 0
    for i,(p,row,r) in enumerate(records):
        if p.available>=start+END or r['status']!='measured':
            continue
        if i>=onset:
            ready += 1
            eligible += int(r['block'] is not None)
        for k,a in r['methods'].items():
            if i<onset:
                output[k]['early'] = True
                continue
            if output[k]['first'] is not None:
                continue
            source = a['source']
            v = np.asarray(a['right_up_m'])
            # Include all frames since this uninterrupted association began,
            # covering both the contrast and any retained unique anchor.
            left = i
            while left and records[left-1][0].epoch==p.epoch and records[left-1][0].observation is not None:
                left -= 1
            if source=='contrast' and (i-left<N+1 or r['block'] is None):
                raise ValueError('contrast predates association')
            quality = prior.bridge(clip,frames,p.observation['track'],records[left][0].frame,p.frame)
            age = row.get('since_unique_s')
            if age is None or p.stamp-age<records[left][0].stamp-1.e-7:
                if quality=='verified':
                    quality = 'unknown'
            split = index[r['block']['split_s']] if source=='contrast' else None
            output[k]['first'] = dict(time=p.available-start-ONSET,source=source,quality=quality,
                error=float(np.linalg.norm(v-target[i])),
                aligned=bool(np.linalg.norm(target[i])>=.1 and v@target[i]>0.),
                exact=split==onset if split is not None else None)
    return dict(ready=ready,eligible=eligible,methods=output)


def evaluate(fleet,clip,spec):
    state = measurements(fleet,clip,spec)
    out = {}
    for case in CASES:
        feed,delta = prior.reports(state,case,(-1)**spec['seed'])
        records = list(observe(clip['optical'],feed))
        out[case] = audit(clip,state,case,delta,records)
    return out


def validate(spec,rows):
    if set(rows)!=set(CASES):
        raise ValueError('missing condition')
    for case,r in rows.items():
        if set(r['methods'])!=set(METHODS) or not 0<=r['eligible']<=r['ready']<=45:
            raise ValueError('invalid support')
        ref = r['methods']['angle60']['first']
        prev = -1.
        for m in (*SCREENED,'angle60'):
            a = r['methods'][m]
            if a['early']!=rows['noisy']['methods'][m]['early']:
                raise ValueError('changed earlier decisions')
            b = a['first']
            if not b:
                prev = math.inf
                continue
            block = b['source']=='contrast'
            if (not 0.<=b['time']<9. or b['time']<prev or not r['ready']
                    or b['quality'] not in ('unknown','wrong','verified')
                    or b['source'] not in ('jump','level','contrast')
                    or b['aligned'] and case in ('noisy','delay','radial150')
                    or not 0<=b['error']<math.inf or block!=(b['exact'] is not None)
                    or block and (not r['eligible'] or ref and ref['time']<=b['time'])
                    or not block and b!=ref):
                raise ValueError('inconsistent earliest response')
            prev = b['time']


def run(source,folder,until):
    plan,jobs = design(source)
    fleet = Fleet()
    return local_replay.run(folder,until,plan,jobs,
        lambda s:evaluate(fleet,verified_clip(source,s['clip']),s),validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.source,a.folder,a.until)
