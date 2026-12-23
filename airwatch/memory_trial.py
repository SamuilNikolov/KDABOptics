"""Test if compensation for short-memory position errors restores directional sensitivity."""
import argparse
from datetime import datetime
from pathlib import Path

import numpy as np

from flight import Fleet
from . import dose_campaign as prior, dose_trial, local_replay
from .dose_grid import compare
from .memory_scale import ADAPTIVE, GATES, MARGINS, METHODS, LAG, HISTORY, DELAY, extend
from .phase_inputs import EYE, scenario
from .recordings import read
from .reserve_protocol import PROJECT, digest, identifier


def design(root):
    base,tasks = prior.design()
    folder = root/'Dose866'
    if read(folder/'plan.json')!=base:
        raise ValueError('changed baseline')
    keys = list(local_replay.task_keys(base,tasks))
    local_replay.inventory(folder,keys,False)
    refs = {identifier(k['spec']):(folder/'jobs'/n,k) for n,k in keys}
    code = {k:digest(PROJECT/'airwatch'/(k+'.py')) for k in
            ('memory_trial','memory_scale','dose_trial','dose_grid','phase_inputs','local_replay')}
    plan = dict(experiment='memory871',split='development',prior=identifier(base),code=code,
                methods=list(METHODS),margins=MARGINS,gates=GATES,lag=LAG,history=HISTORY,delay=DELAY,
                tasks=identifier(tasks),metres=base['metres'],directions=base['directions'])
    return plan,tasks,refs


def measure(fleet,spec):
    scene = scenario(fleet,spec['actor'],spec['phase'],5,spec['seed'],spec['condition'],'development')
    delta = dose_trial.doses(scene,(-1)**spec['seed'])
    points = scene.points.copy()
    if spec['delay_ms']:
        points[scene.t>=0] = scene.delayed[scene.t>=0]
    p = points+scene.noise+delta-EYE
    obs = compare(scene.t,scene.observed,p)
    ratios = extend(scene.t,p,obs)
    # The estimator is finished. Reuse the reference scorer on groups of
    # three columns, preserving identical time, error and coverage definitions.
    old = dict(geometry=scene.reference,**dose_trial.score(scene,delta,obs))
    def score(keys):
        subset = dict(zip(prior.METHODS,(obs['rules'][k] for k in keys),strict=True))
        result = dose_trial.score(scene,delta,dict(obs,rules=subset))
        return dict(zip(keys,(result['methods'][k] for k in prior.METHODS),strict=True))
    extra = score(tuple(MARGINS))
    second = score((*GATES,'peak'))
    if second.pop('peak')!=old['methods']['peak']:
        raise ValueError('changed rescoring')
    extra.update(second)
    i = int(np.searchsorted(scene.t,0.))
    if not np.allclose(ratios[:,i],ratios[0,i],rtol=0.,atol=1.e-9):
        raise ValueError('treatment leaked into prior history')
    return dict(reference=identifier(old),methods=extra,onset_ratio=float(ratios[0,i]))


def reference(spec,refs):
    path,key = refs[identifier(spec)]
    return local_replay.verify(read(path),key,prior.validate)


def validate(spec,row,refs):
    old = reference(spec,refs)
    if (row['reference']!=identifier(old) or set(row['methods'])!=set(ADAPTIVE)
            or not 0<=row['onset_ratio']<float('inf')):
        raise ValueError('changed baseline or incomplete treatment')
    methods = dict(old['methods'],**row['methods'])
    # Use the prior nested comparison for each ordered triplet.
    for names in (('nominal','direct','moderate'),('moderate','cautious','peak'),
                  ('nominal','screened','strict'),('screened','strict','peak')):
        subset = dict(zip(prior.METHODS,(methods[k] for k in names),strict=True))
        prior.validate(spec,dict(old,methods=subset))


def run(root,folder,until):
    plan,tasks,refs = design(root)
    fleet = Fleet()
    return local_replay.run(folder,until,plan,tasks,lambda s:measure(fleet,s),
                            lambda s,r:validate(s,r,refs))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.root,a.folder,a.until)
