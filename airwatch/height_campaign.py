"""Matched development trial of time-profiled vertical error under horizontal drift."""
import argparse
from datetime import datetime
from itertools import product
import math
from pathlib import Path

from flight import Fleet
from . import clock_campaign,local_replay
from .height_trial import ARMS,BOUND,CASES,DURATIONS,ORIGINAL,SIGMAS,measure
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier


def design(source):
    base = read(source/'plan.json')
    if base!=clock_campaign.protocol(8):
        raise ValueError('wrong clock comparison')
    tasks = list(clock_campaign.schedule(base))
    refs = {identifier(spec):obj for spec,obj in local_replay.collect(source,tasks,clock_campaign.validate)}
    code = {name:digest(PROJECT/'airwatch'/(name+'.py')) for name in
            ('axis_profile','height_campaign','height_trial')}
    plan = dict(experiment='height851',split='development',source=identifier(base),code=code,
                references=identifier(refs),cases=list(CASES),arms=list(ARMS),bound=BOUND,
                sigmas=list(SIGMAS),durations=list(DURATIONS),repeats=8)
    return plan,tasks,refs


def validate(spec,rows):
    if [(r['case'],r['sigma'],r['duration'],r['arm']) for r in rows]!=list(product(CASES,SIGMAS,DURATIONS,ARMS)):
        raise ValueError('incomplete height trial')
    index = {}
    for r in rows:
        c,s,d,k = [r[key] for key in ('case','sigma','duration','arm')]
        index[c,s,d,k] = r
        valid = r['status']=='bounded'
        if (r['status'] not in ('bounded','unbounded','inconsistent')
                or not 1<=r['scatter']<math.inf or (r['scatter']>4.)!=(r['status']=='inconsistent')
                or r['valid']!=valid or (r['vector'] is not None)!=(c in ORIGINAL)
                or (c=='radial150')!=(r['expected_m'] is None)):
            raise ValueError('invalid height result status')
        if c not in ('radial150','along10') and r['expected_m']!=(10.*(-1)**spec['seed'] if c.startswith('up') else 0.):
            raise ValueError('incorrect vertical reference')
        lo,x,hi = (r[label+'_m'] for label in ('low','estimate','high'))
        if valid:
            if (not -math.inf<lo<=x<=hi<math.inf or r['sign']!=(1 if lo>0 else -1 if hi<0 else 0)):
                raise ValueError('invalid vertical interval')
        elif any(v is not None for v in (lo,x,hi)) or r['sign']:
            raise ValueError('invalid estimate released')
        if k=='selected':
            if r['mode'] not in ('constant','horizontal','lateral') or r!=dict(index[c,s,d,r['mode']],arm=k):
                raise ValueError('inconsistent model selection')
        elif k!=r['mode']:
            raise ValueError('incorrect fitted model')


def run(source,folder,until):
    if source.resolve()==folder.resolve():
        raise ValueError('choose another destination')
    plan,tasks,refs = design(source)
    fleet = Fleet()
    return local_replay.run(folder,until,plan,tasks,lambda s:measure(fleet,s,refs[identifier(s)]),validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    args = p.parse_args()
    run(args.source,args.folder,args.until)
