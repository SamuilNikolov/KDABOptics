"""Paired development refits at the unchanged first Robust 4.5 response."""
import argparse
from datetime import datetime
from pathlib import Path

import numpy as np

from flight import Fleet
from . import adaptive_trials as prior,local_replay
from .angle_floor import decisions
from .block_contrast import decide,N,project
from .dose_grid import norm
from .joint_change import SPLIT
from .onset_refit import CLOCK,LENGTH,estimate
from .pass_assessment import pack
from .pass_protocol import fingerprint_file
from .reserve_protocol import PROJECT,identifier

PROFILES = ('nominal','quick','slow','middle6','combined','switch','optics','jitter')
CASES = (('control',0),('lateral',15),('lateral',25),('lateral',50),('lateral',100),
         ('vertical',10),('vertical',25),('vertical',50),('north',25),('east',25),
         ('forward',100),('sloped',25),('oblique',50),('radial',150),('ramp',2))
INDEX = [prior.CASES.index(c) for c in CASES]
METHODS = ('original','means','linked','optical','enu')
FIELDS = ('error','aligned','time_error','split_error','scale','nearest','width','up_error',
          'up_aligned','up_min','planar_error')


def design():
    plan = prior.design()
    for name in ('onset_refit','refit_trials'):
        path = 'airwatch/'+name+'.py'
        plan['code'][path] = fingerprint_file(PROJECT/path)
    return dict(experiment='refit895',namespace=plan['namespace'],split='development',
        code=plan['code'],tasks=plan['tasks'],profiles=list(PROFILES),cases=[list(c) for c in CASES],
        methods=list(METHODS),fields=list(FIELDS),delays=plan['delays'],policy='robust45')


def first(t,rays,reports):
    """Choose first observations over the entire stream before inspecting onset or truth."""
    obs,levels = decisions(t,rays,reports)
    b,_,flags = decide(t,rays,reports)
    base = levels['angle60']['active']
    active = base|flags['robust45']
    rows = np.arange(len(reports))
    found = active.any(axis=1)
    idx = active.argmax(axis=1)
    trigger = np.where(found,idx,-1)
    selected = np.maximum(idx,LENGTH-1)
    key = rows,selected
    origin = obs['origin']['joint5'][key]
    jump = obs['changes']['optical'][rows,np.maximum(origin-SPLIT,0)]
    source = np.where(~base[key],2,np.where(origin>=0,1,0))
    original = np.where((origin>=0)[:,None],jump,obs['center'][key])
    original = np.where((source==2)[:,None],b['delta'][rows,selected-N],original)
    # Non-responders use padding to permit a rectangular batch. They are
    # discarded by score. A real early alert is never moved to a later time.
    ix = selected[:,None]+np.arange(1-LENGTH,1)
    fits = estimate(t[ix],rays[ix],reports[rows[:,None],ix])
    return trigger,source,original,fits


def errors(fit,target,onset):
    """Only this scoring layer knows the spatial target and the injected split."""
    delta = fit['value']
    v = fit['velocity']
    difference = delta-target
    return dict(error=norm(difference),aligned=np.sum(delta*target,axis=1)>0.,
        time_error=norm(project(difference,v,CLOCK)),split_error=fit['when']-onset,
        scale=fit['scale'],nearest=fit['nearest'],width=fit['width'],
        up_error=difference[:,-1],up_aligned=delta[:,-1]*target[:,-1]>0.,
        up_min=np.maximum(abs(delta[:,-1])-abs(v[:,-1])*CLOCK,0.),
        planar_error=norm(difference[:,:-1]))


def score(scene,delta,result):
    trigger,source,original,fits = result
    onset = int(np.searchsorted(scene.t,0.))
    if np.any((trigger>=0)&(trigger<onset)):
        if not np.all(trigger==trigger[0]):
            raise ValueError('unpaired prehistory')
        return dict(early=True)
    idx = np.maximum(0,trigger)
    present = trigger>=onset
    if np.any(present&(idx<LENGTH-1)):
        raise ValueError('alert before required history')
    target = delta[np.arange(len(idx)),idx]
    right = scene.right[idx]
    axes = np.stack((right,np.cross(right,scene.ray[idx])),axis=1)
    across = np.einsum('ijk,ik->ij',axes,target)
    across[norm(across)<1.e-7] = 0.
    data = dict(early=False,time=pack(scene.exposure[idx],present),source=pack(source,present),
                size=pack(norm(across),present))
    for name in METHODS:
        if name=='original':
            row = dict(error=norm(original-across),aligned=np.sum(original*across,axis=1)>0.)
        else:
            row = errors(fits[name],target if name=='enu' else across,scene.t[onset])
        data[name] = {k:pack(v.astype(float),present) for k,v in row.items()}
    return data


def station(fleet,spec,plan):
    info,scenes = prior.prepare(fleet,spec,plan['namespace'],'development')
    lookup = prior.profiles(scenes)
    results = {}
    for k in PROFILES:
        scene = lookup[k]
        changes = prior.spatial(scene,spec['sign'])
        results[k] = {}
        for ms in prior.DELAYS:
            x = prior.inputs(scene,changes,ms)
            fit = first(x.stamps,x.rays,x.reports[INDEX])
            results[k][str(ms)] = score(scene,changes[INDEX],fit)
    return dict(info,profiles=results)


def validate(spec,item):
    if set(item['profiles'])!=set(PROFILES):
        raise ValueError('missing profiles')
    for pair in item['profiles'].values():
        if set(pair)!={'0','200'} or pair['0']['early']!=pair['200']['early']:
            raise ValueError('unpaired timing')
        for row in pair.values():
            if row['early']:
                if row!=dict(early=True):
                    raise ValueError('unmasked prehistory')
                continue
            if set(row)!={'early','time','source','size',*METHODS}:
                raise ValueError('incomplete refit')
            for m in METHODS:
                fields = FIELDS[:2] if m=='original' else FIELDS
                if set(row[m])!=set(fields):
                    raise ValueError('missing measurement')
                for t,s,d,c,*values in zip(row['time'],row['source'],row['size'],CASES,
                                            *(row[m][k] for k in fields),strict=True):
                    if t is None:
                        if any(x is not None for x in [s,d,*values]):
                            raise ValueError('outcome without alert')
                        continue
                    e,a = values[:2]
                    if (not 0.<t<9. or s not in (0,1,2) or not 0.<=d<=max(20.,c[1])+1.e-6
                            or not 0.<=e<1.e5 or a not in (0,1) or d==0 and a and m!='enu'):
                        raise ValueError('invalid first response')
                    if m=='original':
                        continue
                    req,split,scale,lo,width,v,correct,vmin,h = values[2:]
                    if (not 0.<=req<=e+1.e-6 or not .1<t-split<2.2 or not 0.<scale<1.e5
                            or not 0.<=vmin<=lo+1.e-6 or not 0.<=width<1.e5 or correct not in (0,1)
                            or abs(np.hypot(h,v)-e)>1.e-5 or not 0.<=h<1.e5):
                        raise ValueError('invalid refit or timing bound')


def run(folder,until):
    plan = design()
    fleet = Fleet()
    return local_replay.run(folder,until,plan,list(prior.tasks()),lambda s:station(fleet,s,plan),validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.folder,a.until)
