"""Measure first-alert gains and costs of guarding optical jumps during changes in noise."""
import argparse
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import numpy as np

from flight import Fleet
from . import adaptive_trials as prior,local_replay,scale_controls
from .block_contrast import N
from .dose_grid import norm
from .joint_change import SPLIT
from .pass_assessment import pack
from .pass_measurements import correlated
from .pass_protocol import fingerprint_file
from .reserve_protocol import PROJECT,identifier
from .scale_changes import METHODS,compare

TAG = 'KDAB-dev-scale898-v1'
PROFILES = ('nominal','quick','middle6','tail6','slow','switch','combined','reset6','reset_switch')


def design():
    base,_ = scale_controls.design()
    code = base['code']
    for name in ('scale_trials','adaptive_trials'):
        path = 'airwatch/'+name+'.py'
        code[path] = fingerprint_file(PROJECT/path)
    return dict(experiment='scale898',split='development',namespace=TAG,code=code,
                profiles=list(PROFILES),methods=list(METHODS),cases=[list(v) for v in prior.CASES],
                delays=list(prior.DELAYS),tasks=identifier(list(prior.tasks())))


def profiles(spec,scenes):
    data = prior.profiles(scenes)
    nominal = data['nominal']
    t = nominal.t
    seed = int(identifier([TAG,'replacement',spec])[:16],16)
    z = np.random.default_rng(seed).normal(size=nominal.noise.shape)
    after = 6.*correlated(t,z,.9)
    for name,k in [('reset6',2.),('reset_switch',1.)]:
        data[name] = replace(nominal,noise=np.where((t>=0.)[:,None],after,k*nominal.noise))
    return {k:data[k] for k in PROFILES}


def assess(scene,delta,result):
    obs,level,kept,blocks,_,arms = result
    onset = int(np.searchsorted(scene.t,0.))
    axes = np.stack((scene.right,np.cross(scene.right,scene.ray)),axis=1)
    target = np.einsum('ijk,qik->qij',axes,delta)
    ids = np.arange(len(delta))
    out = {}
    for method in METHODS:
        guard,branch = method.split('_')
        jumps = kept[guard]
        active = jumps|level|arms[branch]
        if np.any(active[:,:onset]!=active[:1,:onset]):
            raise ValueError('prehistory changed')
        hit = active[:,onset:].any(axis=1)
        first = onset+active[:,onset:].argmax(axis=1)
        ix = ids,first
        change = jumps[ix]
        sustained = ~change&level[ix]
        origin = obs['origin']['joint5'][ix]
        jump = obs['changes']['optical'][ids,np.maximum(0,origin-SPLIT)]
        estimate = np.where(change[:,None],jump,np.where(sustained[:,None],obs['center'][ix],
                            blocks['delta'][ids,first-N]))
        error = norm(estimate-target[ix])
        same = np.sum(estimate*target[ix],axis=1)>0.
        out[method] = dict(early=bool(active[0,:onset].any()),time=pack(scene.exposure[first],hit),
            error=pack(error,hit),aligned=(hit&same&(norm(target[ix])>=.1)).tolist(),
            branch=pack(np.where(change,1,np.where(sustained,2,3)),hit))
    return out


def station(fleet,spec):
    info,scenes = prior.prepare(fleet,spec,TAG,'development')
    results = {}
    for k,s in profiles(spec,scenes).items():
        d = prior.spatial(s,spec['sign'])
        results[k] = {}
        for ms in prior.DELAYS:
            x = prior.inputs(s,d,ms)
            results[k][str(ms)] = assess(s,d,compare(x.stamps,x.rays,x.reports))
    return dict(info,profiles=results)


def validate(spec,r):
    if set(r['profiles'])!=set(PROFILES):
        raise ValueError('missing simulation profile')
    for pair in r['profiles'].values():
        if set(pair)!={'0','200'}:
            raise ValueError('missing clock pair')
        for group in pair.values():
            if set(group)!=set(METHODS):
                raise ValueError('missing method')
            for method,row in group.items():
                guard,addition = method.split('_')
                if type(row['early'])!=bool or row['early']!=pair['0'][method]['early']:
                    raise ValueError('inconsistent early indication')
                original = group['original_'+addition]
                standalone = group[guard+'_none']
                for i,((axis,_),t,e,a,b) in enumerate(zip(prior.CASES,row['time'],row['error'],
                        row['aligned'],row['branch'],strict=True)):
                    ref,base = original['time'][i],standalone['time'][i]
                    if (type(a)!=bool or (e is None)!=(t is None) or (b is None)!=(t is None)
                            or a and (t is None or axis in ('control','radial'))
                            or base is not None and (t is None or t>base)
                            or t is not None and (not .03<=t<9. or not 0.<=e<1.e5 or ref is None or t<ref
                                 or b not in (1,2,3) or addition=='none' and b==3)):
                        raise ValueError('inconsistent response timing or evidence type')


def run(folder,until):
    fleet = Fleet()
    return local_replay.run(folder,until,design(),list(prior.tasks()),lambda s:station(fleet,s),validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.folder,a.until)
