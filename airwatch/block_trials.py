"""Measure the earliest indication when adding one block rule to the angular level policy."""
import argparse
from datetime import datetime
from pathlib import Path

import numpy as np

from flight import Fleet
from . import local_replay
from .angle_floor import decisions
from .block_contrast import N,POST,RULES,decide
from .dose_grid import norm
from .joint_change import SPLIT
from .pass_assessment import pack
from .pass_interventions import CASES,inputs,spatial
from .pass_protocol import design as base,fingerprint_file
from .pass_schedule import DELAYS,PROFILES,prepare,tasks
from .reserve_protocol import PROJECT

REFERENCE = 'angle60'
METHODS = (REFERENCE,*RULES)


def design():
    source = base('joint5')
    code = source['code']
    for name in ('angle_floor','block_contrast','block_trials'):
        path = 'airwatch/'+name+'.py'
        code[path] = fingerprint_file(PROJECT/path)
    return dict(experiment='block890',split='development',namespace='KDAB-dev-block890-v1',
                code=code,reference=REFERENCE,methods={k:list(v) for k,v in RULES.items()},
                tasks=source['tasks'],profiles=source['profiles'],delays=list(DELAYS),cases=source['cases'])


def predict(x):
    args = x.stamps,x.rays,x.reports
    obs,arms = decisions(*args)
    level = arms[REFERENCE]['active']
    block,_,flags = decide(*args)
    return obs,level,block,flags


def assess(scene,delta,obs,level,block,flags):
    """Only the scorer can see the onset, ideal rays or injected direction."""
    t = scene.t
    j = int(np.searchsorted(t,0.))
    if j!=80 or not obs['valid'][j:].all():
        raise ValueError('unexpected support')
    truth = np.einsum('ijk,qik->qij',np.stack((scene.right,np.cross(scene.right,scene.ray)),1),delta)
    cases = np.arange(len(delta))
    out = {}
    for m in METHODS:
        active = level if m==REFERENCE else level|flags[m]
        if np.any(active[:,:j]!=active[:1,:j]):
            raise ValueError('future leakage')
        hit = active[:,j:].any(axis=1)
        first = j+np.argmax(active[:,j:],axis=1)
        idx = cases,first
        # The baseline wins a tie. A block peak ends one sample before release.
        added = hit & ~level[idx]
        origin = obs['origin']['joint5'][idx]
        fit = obs['changes']['optical'][cases,np.maximum(origin-SPLIT,0)]
        base = np.where((origin>=0)[:,None],fit,obs['center'][idx])
        estimate = np.where(added[:,None],block['delta'][cases,first-N],base)
        target = truth[idx]
        signed = (norm(target)>=.1)&(np.sum(estimate*target,axis=1)>0.)
        out[m] = dict(early=bool(active[0,:j].any()),time=pack(scene.exposure[first],hit),
            error=pack(norm(estimate-target),hit),aligned=(hit & signed).tolist(),
            block=added.tolist(),split=pack(t[first-POST]-t[j],added))
    return out


def station(fleet,spec,plan):
    meta,scenes = prepare(fleet,spec,plan['namespace'],'development')
    results = {}
    for profile,scene in scenes:
        delta = spatial(scene,spec['sign'])
        results[profile] = {str(ms):assess(scene,delta,*predict(inputs(scene,delta,ms))) for ms in DELAYS}
    return dict(meta,profiles=results)


def check(spec,result):
    if set(result['profiles'])!=set(PROFILES):
        raise ValueError('missing noise profile')
    for group in result['profiles'].values():
        if set(group)!={'0','200'}:
            raise ValueError('missing delay condition')
        for arms in group.values():
            if set(arms)!=set(METHODS):
                raise ValueError('missing method')
            ref = arms[REFERENCE]
            for m,a in arms.items():
                if (type(a['early']) is not bool or a['early']!=group['0'][m]['early']
                        or ref['early'] and not a['early'] or len(a['time'])!=len(CASES)):
                    raise ValueError('unpaired history')
                for i,((axis,_),t,e,sign,added,split) in enumerate(zip(
                        CASES,a['time'],a['error'],a['aligned'],a['block'],a['split'],strict=True)):
                    b = ref['time'][i]
                    if (type(sign) is not bool or type(added) is not bool
                            or sign and (axis in ('control','radial') or t is None)
                            or (e is None)!=(t is None) or t is not None and not (.03<=t<9. and 0.<=e<1.e6)
                            or b is not None and (t is None or t>b)
                            or added!=(t is not None and (b is None or t<b))
                            or added!=(split is not None) or added and not 1.05<t-split<1.4
                            or not added and (ref['error'][i]!=e or ref['aligned'][i]!=sign)):
                        raise ValueError('inconsistent first response')


def run(folder,until):
    plan = design()
    fleet = Fleet()
    return local_replay.run(folder,until,plan,list(tasks()),lambda s:station(fleet,s,plan),check)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.folder,a.until)
