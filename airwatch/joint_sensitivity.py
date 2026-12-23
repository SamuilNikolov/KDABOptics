"""Analysis of abrupt-change and level evidence on the exact Sustained874 stations."""
import argparse
from datetime import datetime
import math
from pathlib import Path

import numpy as np

from flight import Fleet
from . import local_replay,sustained_campaign as prior,sustained_trial
from .dose_grid import norm
from .dose_trial import values
from .joint_change import CHANNELS,FLOOR,KEEP,POLICIES,SPLIT,run as compare
from .joint_controls import SUBSETS
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier
from .sustained_trial import GRID,generate


def design(root):
    base,tasks,_ = prior.design(root)
    folder = root/'Sustained874'
    if read(folder/'plan.json')!=base:
        raise ValueError('different sensitivity study')
    keys = list(local_replay.task_keys(base,tasks))
    local_replay.inventory(folder,keys,False)
    refs = {identifier(k['spec']):(folder/'jobs'/n,k) for n,k in keys}
    files = ('joint_sensitivity','joint_change','joint_controls','sustained_trial',
             'dose_grid','dose_trial','phase_inputs','stress_noise','local_replay')
    code = {k:digest(PROJECT/'airwatch'/(k+'.py')) for k in files}
    return dict(experiment='joint876',split='development',prior=identifier(base),
                tasks=identifier(tasks),code=code,grid=[list(g) for g in GRID],
                channels={k:list(v) for k,v in CHANNELS.items()},floor=list(FLOOR),keep=KEEP),tasks,refs


def score(scene,delta,obs,active):
    # Reuse the same eight-column scorer, preserving the Peak reference column.
    other = [m for m in sustained_trial.POLICIES if m!='peak']
    aliases = dict(peak='peak',**dict(zip(other,POLICIES[1:],strict=True)))
    reference = sustained_trial.score(scene,delta,obs,{a:active[m] for a,m in aliases.items()})
    results = {m:reference[a] for a,m in aliases.items()}
    target = int(np.searchsorted(scene.t,0.))
    indices = np.arange(len(delta))
    for m,r in results.items():
        flags = active[m][:,target:]
        first = target+np.argmax(flags,axis=1)
        origin = obs['origin'][m][indices,first]
        support = (origin>=0)&flags.any(axis=1)
        j = np.maximum(0,origin-SPLIT)
        change = obs['changes']['enu'][indices,j]
        visual = obs['changes']['optical'][indices,j]
        basis = np.stack((scene.right[target],np.cross(scene.right[target],scene.ray[target])))
        projected = delta[:,target]@basis.T
        def errors(x):
            return values(np.where(support,norm(x),-1.))
        # Deliberately retain early and late fits. Only reference scoring knows
        # the first changed packet, and it never selects a different estimate.
        r.update(origin=np.where(support,origin,-1).tolist(),
                 onset_exact=(support&(origin==target)).tolist(),
                 onset_error=values(np.where(support,abs(scene.t[origin]-scene.t[target]),-1.)),
                 jump_error=errors(change-delta[:,target]),
                 optical_error=errors(visual-projected),
                 mean_onset_error=errors(obs['center'][indices,first]-projected))
    return results


def measure(fleet,spec):
    scene,delta,p = generate(fleet,spec)
    obs,active = compare(scene.t,scene.observed,p)
    return score(scene,delta,obs,active)


def validate(spec,results,refs):
    path,key = refs[identifier(spec)]
    ref = local_replay.verify(read(path),key,lambda s,r:None)['peak']
    if set(results)!=set(POLICIES) or any(results['peak'][k]!=v for k,v in ref.items()):
        raise ValueError('changed reference or missing arm')
    for m,r in results.items():
        if type(r['early']) is not bool or any(len(a)!=len(GRID) for k,a in r.items() if k!='early'):
            raise ValueError('incomplete arm')
        for i,(d,x) in enumerate(GRID):
            t,u = r['first_s'][i],r['follow_s'][i]
            origin = r['origin'][i]
            if (t!=-1. and not 0.<=t<9. or u!=-1. and (t<0 or not t+2.16<=u<9.)
                    or r['still_active'][i] and u<0 or r['aligned'][i] and (t<0 or d in ('control','radial'))
                    or r['peak_supported'][i] and t<0
                    or type(origin) is not int or origin!=-1 and (not 71<=origin<=122 or m not in CHANNELS or t<0)
                    or r['onset_exact'][i]!=(origin==80)
                    or (origin==80)!=(r['onset_error'][i]==0.)):
                raise ValueError('inconsistent event times')
            for present,fields in [
                    (t>=0,('first_error','instant_error','first_estimate','actual')),
                    (u>=0,('follow_error','follow_estimate')),
                    (origin>=0,('onset_error','jump_error','optical_error','mean_onset_error'))]:
                if any((not 0.<=r[k][i]<math.inf if present else r[k][i]!=-1.) for k in fields):
                    raise ValueError('unsupported measurement')
    for left,right in SUBSETS:
        a,b = results[left],results[right]
        if (a['early'] and not b['early'] or any(x>=0 and not 0<=y<=x
                for x,y in zip(a['first_s'],b['first_s'],strict=True))):
            raise ValueError('violated decision nesting')


def run(root,folder,until):
    plan,tasks,refs = design(root)
    fleet = Fleet()
    return local_replay.run(folder,until,plan,tasks,
           lambda s:measure(fleet,s),lambda s,r:validate(s,r,refs))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.root,a.folder,a.until)
