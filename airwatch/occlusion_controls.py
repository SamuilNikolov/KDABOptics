"""Brief interruptions within analytical, unshifted development circuits."""
import argparse
from dataclasses import replace
from datetime import datetime
from itertools import product
from pathlib import Path

from flight import Fleet
from . import local_replay
from .cadence_campaign import fingerprint
from .occluded_change import Occlusion,POLICIES
from .recordings import MODELS
from .reserve_protocol import PROJECT,digest,identifier
from .stress_noise import circuit

PROFILES = ('matched','larger_noise','long6','quick6','rough_bearing','switch','clock','combined')
REPEATS = 20


def code():
    out = fingerprint()
    for k in ('occluded_change','occlusion_controls','stress_noise','step_evidence','phase_inputs',
              'startup_controls','gap_evidence','recordings','local_replay','reserve_protocol','weather_campaign'):
        path = 'airwatch/'+k+'.py'
        out[path] = digest(PROJECT/path)
    return out


def design():
    tasks = [dict(actor=a,seed=i,profile=p) for i,a,p in product(range(REPEATS),MODELS,PROFILES)]
    plan = dict(experiment='occlusion884',split='development',profiles=list(PROFILES),
                policies=list(POLICIES),repeats=REPEATS,code=code(),tasks=identifier(tasks))
    return plan,tasks


def intervals(packets,seed):
    """Rotate gap length across positions, covering all changes at minute or half-minute boundaries."""
    for i in range(25,len(packets)-4,25):
        lost = 1+(i//25+seed)%2
        # For half the draws, mask the packet preceding the nominal gap start.
        j = i-int(seed%4>=2)
        group = packets[j-6:j+lost+3]
        if any(p.observation is None for p in group):
            yield lost,None
            continue
        engine = Occlusion()
        for n,p in enumerate(group):
            if 6<=n<6+lost:
                p = replace(p,observation=None,epoch=None)
            result = engine.push(p)
        yield lost,result


def evaluate(fleet,spec):
    packets = list(circuit(fleet,spec['actor'],spec['seed'],spec['profile']))
    out = {n:dict(lost=n,scheduled=0,measured=0,anchors=0,**dict.fromkeys(POLICIES,0)) for n in (1,2)}
    for n,r in intervals(packets,spec['seed']):
        a = out[n]
        a['scheduled'] += 1
        if r:
            a['measured'] += 1
            a['anchors'] += int(r['prior_in_gate']>=2)
            for method,flag in r['policy'].items():
                a[method] += int(flag)
    return dict(seconds=fleet.info[spec['actor']]['period'],groups=list(out.values()))


def validate(spec,obj):
    seconds = 600 if spec['actor'] in ('C172P','DA42','DA62') else 960
    if (obj['seconds']!=seconds or [r['lost'] for r in obj['groups']]!=[1,2]
            or sum(r['scheduled'] for r in obj['groups'])!=seconds//5-1):
        raise ValueError('incomplete exposure')
    for r in obj['groups']:
        if (not 0<=r['strict']<=r['guarded']<=r['timed']<=r['contrast']<=r['anchors']<=r['measured']<=r['scheduled']
                or spec['profile']!='combined' and r['measured']!=r['scheduled']):
            raise ValueError('inconsistent interruption study')


def run(folder,until):
    fleet = Fleet()
    plan,tasks = design()
    return local_replay.run(folder,until,plan,tasks,lambda s:evaluate(fleet,s),validate)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = parser.parse_args()
    run(a.folder,a.until)
