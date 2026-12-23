"""Compare averaging-window and packet-based noise scales against frozen phase receipts."""
import argparse
from datetime import datetime
from pathlib import Path

from flight import Fleet
from . import local_replay
from .phase_campaign import protocol as phase_plan,schedule,validate as check_phase
from .phase_inputs import CASES,END,scenario
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier
from .scale_trial import METHODS,trial


def design(source,verify_code=True):
    base = read(source/'plan.json')
    if base['repeats']!=4 or (verify_code and phase_plan(4)!=base):
        raise ValueError('incompatible phase design')
    code = {k:digest(PROJECT/'airwatch'/(k+'.py')) for k in
            ('scale_campaign','scale_trial','residual_scale')}
    tasks = list(schedule(base))
    refs = {}
    hashes = []
    if len(tasks)!=3200:
        raise ValueError('unexpected station schedule')
    for spec,obj in local_replay.collect(source,tasks,check_phase):
        hashes.append(identifier(obj))
        refs[identifier(spec)] = obj
    plan = dict(experiment='scale844',split='development',source=identifier(base),cases=list(CASES),
                code=code,methods=list(METHODS),references=identifier(hashes))
    return plan,tasks,refs


def measure(fleet,spec,ref):
    scene = scenario(fleet,**spec)
    if scene.reference!=ref['reference']:
        raise ValueError('changed phase geometry')
    return list(trial(scene,spec['hz'],ref['sign']))


def validate(spec,rows,ref):
    if [(r['case'],r['method']) for r in rows]!=[(c,m) for c in CASES for m in METHODS]:
        raise ValueError('unexpected comparison arms')
    original = {r['case']:r for r in ref['rows']}
    signatures = {}
    scales = {}
    for r in rows:
        m,s,t = r['method'],r['scale'],r['delay_s']
        signature = r['early'],s,r['calibrated']
        if signatures.setdefault(m,signature)!=signature or not 1<=s<=4.:
            raise ValueError('inconsistent pre-intervention history')
        if t is not None and not 0<=t<END:
            raise ValueError('response outside evaluation window')
        key = {'nominal':'optical','roughness':'scaled'}.get(m)
        earlier = original[r['case']]
        if key and (earlier[key+'_s']!=t or earlier['early_'+key]!=r['early']):
            raise ValueError('inconsistent reference indicators')
        scales[m] = s
    if scales['nominal']!=1. or scales['minimum']!=min(scales['roughness'],scales['residual']):
        raise ValueError('wrong scale selection')


def run(source,folder,until):
    if source.resolve()==folder.resolve():
        raise ValueError('choose a new folder')
    plan,tasks,refs = design(source)
    fleet = Fleet()
    return local_replay.run(folder,until,plan,tasks,
                            lambda s:measure(fleet,s,refs[identifier(s)]),
                            lambda s,r:validate(s,r,refs[identifier(s)]))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    args = p.parse_args()
    run(args.source,args.folder,args.until)
