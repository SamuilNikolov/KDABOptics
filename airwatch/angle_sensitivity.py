"""Development cost of extra persistent angular uncertainty on sustained and gradual shifts."""
import argparse
from datetime import datetime
from pathlib import Path

from flight import Fleet
from . import local_replay
from .angle_floor import ANGLES,decisions
from .pass_assessment import evaluate
from .pass_interventions import inputs,spatial
from .pass_protocol import design as original,fingerprint_file
from .pass_schedule import DELAYS,prepare,tasks,validate
from .reserve_protocol import PROJECT


def design():
    source = original('joint5')
    code = source['code']
    for name in ('angle_floor','angle_sensitivity'):
        path = 'airwatch/'+name+'.py'
        code[path] = fingerprint_file(PROJECT/path)
    return dict(experiment='angle888',namespace='KDAB-dev-angle888-v1',split='development',
                thresholds=ANGLES,code=code,tasks=source['tasks'],cases=source['cases'],
                profiles=source['profiles'],delays=list(DELAYS))


def decisions_for(observation):
    evidence,out = decisions(observation.stamps,observation.rays,observation.reports)
    # Same jump onsets for all variants. Any difference arises from level support.
    for k in out:
        evidence['origin'][k] = evidence['origin']['joint5']
    return evidence,{k:entry['active'] for k,entry in out.items()}


def station(fleet,spec,plan):
    info,scenes = prepare(fleet,spec,plan['namespace'],'development')
    results = {}
    for profile,scene in scenes:
        delta = spatial(scene,spec['sign'])
        results[profile] = {}
        for ms in DELAYS:
            evidence,votes = decisions_for(inputs(scene,delta,ms))
            results[profile][str(ms)] = evaluate(scene,delta,evidence,votes,tuple(ANGLES))
    return dict(info,profiles=results)


def check(spec,data):
    validate(spec,data,tuple(ANGLES))
    for profile in data['profiles'].values():
        for group in profile.values():
            outcomes = [group['methods'][k] for k in ANGLES]
            for left,right in zip(outcomes,outcomes[1:]):
                if right['early'] and not left['early']:
                    raise ValueError('non-nested prehistory')
                if any(b is not None and (a is None or b<a)
                       for a,b in zip(left['time'],right['time'],strict=True)):
                    raise ValueError('higher threshold gave earlier response')


def run(folder,until):
    fleet = Fleet()
    plan = design()
    return local_replay.run(folder,until,plan,list(tasks()),lambda s:station(fleet,s,plan),check)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.folder,a.until)
