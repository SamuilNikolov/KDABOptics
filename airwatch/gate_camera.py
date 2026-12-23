"""Development transfer of the fixed release choice to recorded synthetic optical tracks."""
import argparse
from datetime import datetime
from itertools import product
from math import hypot,isclose,isfinite
from pathlib import Path

import numpy as np

from flight import Fleet
from . import block_camera as base,historical_pair,local_replay
from .change_stream import Reporter
from .check_confirmation import PLAN
from .gap_evidence import aligned
from .gate_selection import selection
from .gate_stream import Stream
from .pass_measurements import correlated
from .pass_protocol import fingerprint_file
from .recordings import read
from .refit_stream import History
from .reserve_protocol import PROJECT,identifier
from .rolling_contrast import Companion
from .step_replay import verified_clip

TAG = 'KDAB-synthetic-camera905-replacement-v1'
PROFILES = (*base.PROFILES,'reset_switch')
CASES = base.CASES
ASSOCIATIONS = ('ordinary','historical')
METHODS = ('angle60','linked','gate')


def design(source):
    plan = read(PLAN)
    if plan['winner']!=selection()[0]:
        raise ValueError('expected the locked development ranking')
    previous,_ = base.design(source)
    code = dict(previous['code'])
    for k in ('gate_camera','gate_stream','historical_pair','refit_stream','onset_refit',
              'release_gate','adaptive_contrast','pass_measurements','stress_noise'):
        path = 'airwatch/'+k+'.py'
        code[path] = fingerprint_file(PROJECT/path)
    for path in ('docs/GATE_CAMERA.md','docs/CONFIRM_903_904.json'):
        code[path] = fingerprint_file(PROJECT/path)
    for k,v in code.items():
        if k in plan['code'] and fingerprint_file(PROJECT/k)!=plan['code'][k]:
            raise ValueError('changed analytical dependency '+k)
    jobs = [dict(clip=c,seed=i,profile=p) for i,c,p in product(range(12),sorted(previous['clips']),PROFILES)]
    return dict(experiment='camera905',split='development',code=code,winner=plan['winner'],
                clips=previous['clips'],profiles=list(PROFILES),cases=list(CASES),replacement=TAG,
                methods=list(METHODS),associations=list(ASSOCIATIONS),tasks=identifier(jobs)),jobs


def measurements(fleet,clip,spec):
    if spec['profile']!='reset_switch':
        return base.measurements(fleet,clip,spec)
    state = base.measurements(fleet,clip,dict(spec,profile='nominal'))
    seed = int(identifier([TAG,spec['clip'],spec['seed']])[:16],16)
    noise = np.random.default_rng(seed).normal(size=state[6].shape)
    state[6] = np.where((state[0]>=base.ONSET)[:,None],6.*correlated(state[1],noise,.9),state[6])
    return state


def ordinary(frames,feed):
    key = None
    for p in aligned(frames,feed,5):
        if p.observation is None or p.point is None or p.epoch is None:
            key = None
            yield historical_pair.Linked(p,'none',p.frame,0,None,None)
            continue
        current = p.epoch,p.observation['track'],tuple(p.observation['eye_enu'])
        if current!=key or abs(p.stamp-last-.2)>.1000001:
            left,count,anchor = p.frame,0,None
        key,last = current,p.stamp
        unique = base.prior.separation(p.observation,p.point)<=base.GATE
        if unique:
            count += 1
            anchor = p.stamp
        yield historical_pair.Linked(p,'unique' if unique else 'history_only',left,count,
                                     None if anchor is None else p.stamp-anchor,None)


def observe(frames,feed,association,policy):
    """No label, scenario, profile, intervention time or model-specific input."""
    stream = dict(ordinary=ordinary,historical=historical_pair.samples)[association]
    reporter,companion,history,gate = Reporter(),Companion(),History(),Stream(policy)
    for link in stream(frames,feed):
        p = link.packet
        row = reporter.push(p,link.support)
        result = companion.push(p,reporter,row['peak'],row)
        raw = result.get('methods',{}).get('robust45')
        fit = history.push(p,raw is not None)
        response = gate.push(p,row['peak'],result)
        active = {}
        if result.get('angle60'):
            active['angle60'] = raw['source'],raw['right_up_m']
        if raw is not None:
            v = fit['linked']['optical_right_up_m'] if fit['status']=='measured' else None
            active['linked'] = raw['source'],v
        if response['active']:
            active['gate'] = response['source'],response['right_up_m']
        yield link,result['status']=='measured',active


def audit(clip,state,case,delta,observations):
    frames = clip['optical']
    start = frames[0]['t']
    target = base.prior.camera.reference(state,delta,case)
    out = {m:dict(early=False,first=None) for m in METHODS}
    ready = 0
    for i,(link,measured,alerts) in enumerate(observations):
        p = link.packet
        if p.stamp!=state[1][i]:
            raise ValueError('different sensor schedule')
        if p.available>=start+base.END:
            break
        if state[0][i]<base.ONSET:
            for m in alerts:
                out[m]['early'] = True
            continue
        ready += int(measured)
        for m,(src,v) in alerts.items():
            if out[m]['first'] is not None:
                continue
            quality = base.prior.bridge(clip,frames,p.observation['track'],link.left,p.frame)
            if not link.unique and quality=='verified':
                quality = 'unknown'
            goal = target[i]
            if np.linalg.norm(goal)<1.e-7:
                goal = np.zeros(2)
            out[m]['first'] = dict(time=p.available-start-base.ONSET,source=src,quality=quality,
                support=link.support,count=link.unique,age=link.age,competed=link.competed is not None,
                target=goal.tolist(),value=v,error=None if v is None else float(np.linalg.norm(goal-v)),
                aligned=bool(v is not None and np.linalg.norm(goal)>=.1 and np.dot(goal,v)>0.))
    return dict(ready=ready,methods=out)


def evaluate(fleet,clip,spec,policy,cases=CASES):
    state = measurements(fleet,clip,spec)
    rows = {}
    for c in cases:
        rows[c] = {}
        for association in ASSOCIATIONS:
            feed,delta = base.prior.reports(state,c,(-1)**spec['seed'])
            observations = list(observe(clip['optical'],feed,association,policy))
            rows[c][association] = audit(clip,state,c,delta,observations)
    return rows


def validate(spec,rows,cases=CASES):
    if set(rows)!=set(cases):
        raise ValueError('missing intervention')
    for c,pair in rows.items():
        if set(pair)!=set(ASSOCIATIONS):
            raise ValueError('missing association')
        for association,r in pair.items():
            if set(r['methods'])!=set(METHODS) or not 0<=r['ready']<=45:
                raise ValueError('missing response')
            for m,y in r['methods'].items():
                if type(y['early'])!=bool or y['early']!=rows['noisy'][association]['methods'][m]['early']:
                    raise ValueError('prehistory changed')
                a = y['first']
                if a is None:
                    continue
                age,source = a['age'],a['source']
                if (not r['ready'] or not 0<=a['time']<9. or type(a['competed'])!=bool
                        or a['support'] not in ('unique','competing','history_only')
                        or a['quality'] not in ('verified','unknown','wrong')
                        or not 0<=a['count']<=80 or (age is None)!=(a['count']==0)
                        or age is not None and not 0.<=age<16.
                        or not a['count'] and a['quality']=='verified'
                        or a['support']=='unique' and age!=0.
                        or a['support']=='competing' and not a['competed']
                        or association=='ordinary' and a['competed']
                        or source not in ('jump','level','block','contrast')
                        or source=='block' and m!='gate' or source=='contrast' and m!='linked'):
                    raise ValueError('invalid attribution or timing')
                goal,v = a['target'],a['value']
                if (len(goal)!=2 or not all(map(isfinite,goal)) or c in CASES[:3] and any(goal)
                        or type(a['aligned'])!=bool or (v is None)!=(a['error'] is None)
                        or v is None and (m!='linked' or a['aligned'])):
                    raise ValueError('invalid target')
                if v is not None:
                    error = hypot(*(x-y for x,y in zip(goal,v,strict=True)))
                    dot = sum(x*y for x,y in zip(goal,v,strict=True))
                    if (not isclose(error,a['error'],abs_tol=1.e-7) or not 0.<=error<1.e5
                            or a['aligned']!=(hypot(*goal)>=.1 and dot>0.)):
                        raise ValueError('invalid optical error')


def run(source,folder,until):
    plan,jobs = design(source)
    fleet = Fleet()
    policy = plan['winner']['method']
    return local_replay.run(folder,until,plan,jobs,lambda s:evaluate(
        fleet,verified_clip(source,s['clip']),s,policy),validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.source,a.folder,a.until)
