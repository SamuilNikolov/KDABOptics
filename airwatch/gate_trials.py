"""Development sensitivity to paired spatial and clock changes with current-state requirements."""
import argparse
from datetime import datetime
from pathlib import Path

import numpy as np

from flight import Fleet
from . import gate_controls,local_replay,scale_trials
from .dose_grid import norm
from .pass_assessment import pack
from .pass_protocol import fingerprint_file
from .pass_schedule import tasks,prepare,DELAYS
from .pass_interventions import CASES as ALL,inputs,spatial
from .release_gate import METHODS,evidence,first
from .reserve_protocol import PROJECT,identifier

TAG = 'KDAB-development-release902-v1'
PROFILES = scale_trials.PROFILES
CASES = (('control',0),*((a,d) for a in ('lateral','vertical') for d in (10,15,25,50,100)),
         ('oblique',25),('sloped',25),('east',25),('north',25),('forward',100),
         ('radial',150),('ramp',1),('ramp',2))
INDEX = [ALL.index(k) for k in CASES]


def design():
    earlier,_ = gate_controls.design()
    code = earlier['code']
    for name in ('gate_trials','scale_trials','adaptive_trials'):
        path = 'airwatch/'+name+'.py'
        code[path] = fingerprint_file(PROJECT/path)
    return dict(experiment='gate902',split='development',namespace=TAG,code=code,
                profiles=list(PROFILES),methods=list(METHODS),cases=[list(v) for v in CASES],
                delays=list(DELAYS),tasks=identifier(list(tasks())),rules=earlier['rules'])


def assess(scene,delta,obs,methods=METHODS):
    onset = int(np.searchsorted(scene.t,0.))
    axes = np.stack((scene.right,np.cross(scene.right,scene.ray)),axis=1)
    target = np.einsum('ijk,qik->qij',axes,delta)
    rows = np.arange(len(delta))
    results = {}
    for m in methods:
        early,hit,j,src,v = first(obs,m,onset)
        goal = target[rows,j]
        aligned = hit&(norm(goal)>=.1)&(np.sum(v*goal,axis=1)>0.)
        results[m] = dict(early=early,time=pack(scene.exposure[j],hit),error=pack(norm(v-goal),hit),
                          aligned=aligned.tolist(),branch=src.tolist())
    return results


def station(fleet,spec):
    info,scenes = prepare(fleet,spec,TAG,'development')
    # Keep reset innovations paired across delays, while separating the draw from Scale898.
    measurements = scale_trials.profiles(dict(spec,source=TAG),scenes)
    result = {}
    for k in PROFILES:
        s = measurements[k]
        d = spatial(s,spec['sign'])
        result[k] = {}
        for ms in DELAYS:
            x = inputs(s,d,ms)
            obs = evidence(x.stamps,x.rays,x.reports[INDEX])
            result[k][str(ms)] = assess(s,d[INDEX],obs)
    return dict(info,profiles=result)


def validate(spec,record):
    if set(record['profiles'])!=set(PROFILES):
        raise ValueError('incomplete settings')
    for pair in record['profiles'].values():
        if set(pair)!={'0','200'}:
            raise ValueError('incomplete delays')
        for group in pair.values():
            if set(group)!=set(METHODS):
                raise ValueError('missing method')
            for m,r in group.items():
                base = group[m.split('_')[0]]
                if (type(r['early'])!=bool or r['early']!=pair['0'][m]['early'] or r['early'] and not base['early']):
                    raise ValueError('changed prior output')
                for i,((axis,_),t,e,a,b) in enumerate(zip(CASES,r['time'],r['error'],r['aligned'],r['branch'],strict=True)):
                    old = base['time'][i]
                    if (type(a)!=bool or type(b)!=int or not 0<=b<=3
                            or (t is None)!=(e is None) or (t is None)!=(b==0)
                            or a and (t is None or axis in ('control','radial'))
                            or t is not None and (old is None or t<old or not 0.<t<9. or not 0.<=e<1.e6)
                            or m=='angle60' and b==3):
                        raise ValueError('invalid gated estimate')


def run(folder,until):
    plan = design()
    fleet = Fleet()
    return local_replay.run(folder,until,plan,list(tasks()),lambda s:station(fleet,s),validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.folder,a.until)
