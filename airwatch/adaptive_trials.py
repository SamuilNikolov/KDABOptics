"""Angle60 and adaptive contrast sensitivity, with paired measurements and conditional timing limits."""
import argparse
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import numpy as np

from flight import Fleet
from . import adaptive_controls as controls,local_replay
from .adaptive_contrast import N,POST,predict
from .angle_floor import decisions
from .block_contrast import project
from .dose_grid import norm
from .joint_change import SPLIT
from .pass_assessment import pack
from .pass_interventions import CASES,inputs,spatial
from .pass_protocol import fingerprint_file
from .pass_schedule import DELAYS,PROFILES,prepare,tasks
from .reserve_protocol import PROJECT,identifier
from .stress_noise import transform

PROFILES_ALL = (*PROFILES,'middle6','tail6','switch','sudden6')
METHODS = controls.ALL
TAG = 'KDAB-dev-adaptive893-v1'


def design():
    prior,_ = controls.design()
    code = prior['code']
    code['airwatch/adaptive_trials.py'] = fingerprint_file(PROJECT/'airwatch/adaptive_trials.py')
    return dict(experiment='adaptive893',split='development',namespace=TAG,code=code,
                profiles=list(PROFILES_ALL),methods=list(METHODS),variants=prior['variants'],
                tasks=identifier(list(tasks())),cases=[list(c) for c in CASES],delays=list(DELAYS))


def profiles(base):
    all_ = dict(base)
    nominal = all_['nominal']
    n,t = nominal.noise,nominal.t
    middle = 2.*transform(n,t,.65)
    all_['middle6'] = replace(nominal,noise=middle)
    all_['tail6'] = replace(nominal,noise=2.*transform(n,t,.8))
    all_['switch'] = replace(nominal,noise=n*np.where(t>=0.,2.,1.)[:,None])
    all_['sudden6'] = replace(nominal,noise=np.where((t>=0.)[:,None],middle,all_['quick'].noise))
    return all_


def estimate(x):
    args = x.stamps,x.rays,x.reports
    obs,levels = decisions(*args)
    b,_,flags = predict(*args)
    return obs,levels['angle60']['active'],b,flags


def assess(scene,delta,obs,base,b,flags):
    """Classify first release and measure clock-compatible errors only after prediction."""
    t = scene.t
    j = int(np.searchsorted(t,0.))
    if j!=80 or not obs['valid'][j:].all():
        raise ValueError('unexpected measurement grid')
    axes = np.stack((scene.right,np.cross(scene.right,scene.ray)),axis=1)
    truth = np.einsum('ijk,qik->qij',axes,delta)
    ids = np.arange(len(delta))
    records = {}
    for m in METHODS:
        active = base if m=='angle60' else base|flags[m]
        if np.any(active[:,:j]!=active[:1,:j]):
            raise ValueError('prehistory changed')
        hit = active[:,j:].any(axis=1)
        first = j+np.argmax(active[:,j:],axis=1)
        idx = ids,first
        block = hit&~base[idx]
        origin = obs['origin']['joint5'][idx]
        jump = obs['changes']['optical'][ids,np.maximum(0,origin-SPLIT)]
        ordinary = np.where((origin>=0)[:,None],jump,obs['center'][idx])
        key = ids,first-N
        chosen = np.where(block[:,None],b['delta'][key],ordinary)
        target = truth[idx]
        error = chosen-target
        # Use the observed chord and the identical bound even in the zero-delay arm.
        velocity = b['velocity'][key]
        required = norm(project(error,velocity,.25))
        nearest = norm(project(chosen,velocity,.25))
        half = np.abs(velocity)*.25
        span = np.maximum(norm(chosen+velocity*.25),norm(chosen-velocity*.25))-nearest
        records[m] = dict(early=bool(active[0,:j].any()),time=pack(scene.exposure[first],hit),
            error=pack(norm(error),hit),aligned=(hit&(norm(target)>=.1)&(np.sum(target*chosen,axis=1)>0.)).tolist(),
            split=pack(t[first-POST]-t[j],block),required=pack(required,block),
            width=pack(span,block),nearest=pack(nearest,block),
            lower_right=pack(np.maximum(abs(chosen[:,0])-half[:,0],0.),block),
            lower_up=pack(np.maximum(abs(chosen[:,1])-half[:,1],0.),block))
    return records


def station(fleet,spec,plan):
    info,scenes = prepare(fleet,spec,plan['namespace'],'development')
    result = {}
    for name,scene in profiles(scenes).items():
        delta = spatial(scene,spec['sign'])
        result[name] = {str(ms):assess(scene,delta,*estimate(inputs(scene,delta,ms))) for ms in DELAYS}
    return dict(info,profiles=result)


def validate(spec,result):
    if set(result['profiles'])!=set(PROFILES_ALL):
        raise ValueError('incomplete profiles')
    keys = ('time','error','aligned','split','required','width','nearest','lower_right','lower_up')
    for profile in result['profiles'].values():
        if set(profile)!={'0','200'}:
            raise ValueError('missing timing arm')
        for arms in profile.values():
            if set(arms)!=set(METHODS):
                raise ValueError('missing comparison arm')
            ref = arms['angle60']
            for m,a in arms.items():
                if (type(a['early']) is not bool or a['early']!=profile['0'][m]['early']
                        or ref['early'] and not a['early'] or set(a)!={'early',*keys}):
                    raise ValueError('inconsistent early decisions')
                for i,((axis,_),*values) in enumerate(zip(CASES,*(a[k] for k in keys),strict=True)):
                    t,e,aligned,split,req,width,nearest,h,v = values
                    old = ref['time'][i]
                    block = t is not None and (old is None or t<old)
                    if (type(aligned) is not bool or aligned and (t is None or axis in ('control','radial'))
                            or old is not None and (t is None or t>old) or (e is None)!=(t is None)
                            or t is not None and not (.03<=t<9. and 0.<=e<1.e6)
                            or any((x is not None)!=block for x in values[3:])
                            or block and (not 1.05<t-split<1.4 or not 0<=req<=e+1.e-6
                                        or any(not 0<=x<1.e6 for x in values[5:])
                                        or max(h,v)>nearest+1.e-6)
                            or not block and (ref['error'][i]!=e or ref['aligned'][i]!=aligned)):
                        raise ValueError('invalid decision or timing envelope')


def run(folder,until):
    plan = design()
    fleet = Fleet()
    return local_replay.run(folder,until,plan,list(tasks()),lambda s:station(fleet,s,plan),validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.folder,a.until)
