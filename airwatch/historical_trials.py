"""First-response comparison while an older visual lock still exists."""
import argparse
from datetime import datetime
from pathlib import Path

import numpy as np
from flight import Fleet
from . import block_camera as earlier,historical_pair,local_replay
from .check_block_camera import METRICS,verify
from .recordings import read
from .reserve_protocol import PROJECT,identifier,digest
from .step_replay import verified_clip

PROFILES = ('nominal','quick','switch')
CASES = earlier.CASES
POLICY = 'robust45'


def design(source,archive):
    verify()
    plan,tasks = earlier.design(source)
    manifest = read(METRICS/'block_891'/'manifest.json')
    if manifest['plan']!=plan or plan!=read(archive/'plan.json'):
        raise ValueError('different image data')
    refs = {identifier(k):r for k,r in local_replay.collect(archive,tasks,earlier.validate)}
    if identifier([identifier([s,refs[identifier(s)]]) for s in tasks])!=manifest['rows']:
        raise ValueError('changed image results')
    selected = [s for s in tasks if s['profile'] in PROFILES]
    code = dict(plan['code'])
    for name in ('onset_refit','refit_stream','historical_pair','historical_trials'):
        path = 'airwatch/'+name+'.py'
        code[path] = digest(PROJECT/path)
    return dict(experiment='historical900',split='development',code=code,policy=POLICY,clips=plan['clips'],
                profiles=list(PROFILES),tasks=identifier(selected),references=manifest['rows'],
                cases=list(CASES)),selected,refs


def audit(clip,state,delta,case,history):
    frames = clip['optical']
    start = frames[0]['t']
    targets = earlier.prior.camera.reference(state,delta,case)
    first = None
    early = ready = False
    conflicts = 0
    for i,(link,measured,alert,fit) in enumerate(history):
        p = link.packet
        if p.stamp!=state[1][i]:
            raise ValueError('misaligned reports')
        if p.available>=start+earlier.END:
            break
        conflicts += int(link.support=='competing')
        if state[0][i]<earlier.ONSET:
            early |= alert is not None
            continue
        ready |= measured
        if alert is None or first is not None:
            continue
        quality = earlier.prior.bridge(clip,frames,p.observation['track'],link.left,p.frame)
        if not link.unique and quality=='verified':
            quality = 'unknown'
        goal = targets[i]
        def compare(value):
            return dict(aligned=bool(np.linalg.norm(goal)>=.1 and np.dot(value,goal)>0.),
                        error=float(np.linalg.norm(goal-value)))
        refit = compare(fit['linked']['optical_right_up_m']) if fit['status']=='measured' else None
        first = dict(time=p.available-start-earlier.ONSET,source=alert['source'],quality=quality,
                     count=link.unique,age=link.age,competition=link.competed,
                     provisional=link.support!='unique' or link.competed is not None,
                     support=link.support,refit=refit,**compare(alert['right_up_m']))
    return dict(early=bool(early),ready=bool(ready),conflicts=conflicts,first=first)


def block(fleet,clip,s):
    state = earlier.measurements(fleet,clip,s)
    output = {}
    for c in CASES:
        feed,d = earlier.prior.reports(state,c,(-1)**s['seed'])
        history = list(historical_pair.observe(clip['optical'],feed))
        output[c] = audit(clip,state,d,c,history)
    return output


def validate(spec,data):
    if set(data)!=set(CASES):
        raise ValueError('missing intervention')
    for c,r in data.items():
        a = r['first']
        if (r['early']!=data['noisy']['early'] or not 0<=r['conflicts']<=80
                or type(r['ready'])!=bool or type(r['early'])!=bool):
            raise ValueError('inconsistent history')
        if a is None:
            continue
        age,contest = a['age'],a['competition']
        if (not r['ready'] or a['quality'] not in ('verified','unknown','wrong')
                or not 0.<=a['time']<9. or not 0<=a['count']<=80
                or (age is None)!=(a['count']==0) or age is not None and not 0.<=age<16.
                or not a['count'] and a['quality']=='verified'
                or contest is not None and (not r['conflicts'] or not 0.<=contest<16.)
                or a['support'] not in ('unique','history_only','competing')
                or a['provisional']!=(contest is not None or a['support']!='unique')
                or a['support']=='unique' and age!=0. or a['support']=='competing' and contest is None
                or a['source'] not in ('jump','level','contrast')):
            raise ValueError('invalid link or timing')
        for x in (a,a['refit']):
            if x and (not 0.<=x['error']<1.e5 or type(x['aligned'])!=bool or x['aligned'] and c in CASES[:3]):
                raise ValueError('invalid spatial outcome')


def run(source,archive,folder,until):
    plan,tasks,_ = design(source,archive)
    fleet = Fleet()
    return local_replay.run(folder,until,plan,tasks,lambda s:block(fleet,verified_clip(source,s['clip']),s),
                            validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('archive',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.source,a.archive,a.folder,a.until)
