"""Bounded matched comparison of radial jumps across native Diamond image tracks."""
import argparse
from datetime import datetime
from itertools import product
from math import isfinite
from pathlib import Path

from flight import Fleet
from . import local_replay
from .cadence_campaign import END,ONSET
from .pose_campaign import protocol as pose_protocol,schedule
from .range_trial import HZ,CASES,RULES,METHODS,SIZES,block
from .reserve_protocol import PROJECT,digest,identifier
from .step_replay import verified_clip


def protocol(source,repeats):
    pose = pose_protocol(source,repeats)
    code = pose['code'].copy()
    for module in ('range_campaign','range_trial','range_monitor','range_contrast',
                   'gap_evidence','step_evidence','prior_scatter'):
        file = 'airwatch/'+module+'.py'
        code[file] = digest(PROJECT/file)
    return dict(experiment='range850',split='development',source=pose['source'],
                paired_protocol=identifier(pose),clips=pose['clips'],arms=pose['arms'],
                repeats=repeats,code=code,hz=HZ,cases=list(CASES),sizes=list(SIZES),
                methods=list(METHODS),rules=list(RULES))


def validate(spec,rows):
    keys = [(r['case'],r['half'],r['method'],r['rule']) for r in rows]
    if keys!=list(product(CASES,SIZES,METHODS,RULES)):
        raise ValueError('incomplete range design')
    early,paired = {},{}
    for r in rows:
        case,n,method,rule = (r[k] for k in ('case','half','method','rule'))
        expected = int(case[6:])*(-1)**spec['seed'] if case.startswith('radial') else 0
        if r['expected_m']!=expected or early.setdefault((n,method,rule),r['early'])!=r['early']:
            raise ValueError('incorrect dose or unequal prior behavior')
        known = r['known_status']=='available'
        scatter = r['known_scatter_m']
        if (not 0<=r['available']<=r['windows']<=(END-ONSET)*HZ
                or known!=(r['known_m'] is not None) or known!=(scatter is not None)
                or known and (not r['available'] or not isfinite(r['known_m']) or not 0<=scatter<float('inf'))
                or r['peak_m'] is not None and (not known or not isfinite(r['peak_m']))
                or r['known_alert'] and not known):
            raise ValueError('inconsistent known boundary')
        delay,change,error = r['delay_s'],r['change_m'],r['onset_error_s']
        if ((delay is None)!=(change is None) or (delay is None)!=(error is None)
                or delay is not None and (not 0<=delay<END-ONSET or not -2.<error<delay
                                          or not 25<=abs(change)<float('inf'))
                or r['verified'] and (delay is None or not r['available'])
                or error==0 and (r['verified']!=known or known and not r['known_alert'])):
            raise ValueError('inconsistent first range response')
        base = paired.setdefault((case,n,method),r)
        if (any(r[k]!=base[k] for k in ('known_m','known_status','known_scatter_m','peak_m','available','windows'))
                or r['known_alert'] and not base['known_alert']
                or r['early'] and not base['early']
                or delay is not None and (base['delay_s'] is None or delay<base['delay_s'])):
            raise ValueError('joint rule must be a subset of size responses')


def measure(fleet,source,plan,spec):
    clip = verified_clip(source,spec['clip'])
    arm = plan['arms'][spec['clip']]
    if (clip['actor']!=arm['actor'] or clip['phase']!=arm['phase'] or clip['weather']!='WX_Heavy'
            or len(clip['optical'])!=480 or identifier([f['t'] for f in clip['optical']])!=arm['clock']):
        raise ValueError('wrong optical input')
    return list(block(fleet,clip,spec['seed']))


def run(source,folder,until,repeats):
    if source.resolve()==folder.resolve():
        raise ValueError('expected different output folder')
    plan = protocol(source,repeats)
    fleet = Fleet()
    return local_replay.run(folder,until,plan,schedule(plan),
                            lambda s:measure(fleet,source,plan,s),validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--repeats',type=int,default=12)
    args = p.parse_args()
    run(args.source,args.folder,args.until,args.repeats)
