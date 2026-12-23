"""Bounded 30–90 s timing profile replay against Clock845 references."""
import argparse
from datetime import datetime
from itertools import product
import math
from pathlib import Path

from flight import Fleet
from . import clock_campaign,local_replay
from .motion_clock_trial import CASES,CONTROL,DURATIONS,METHODS,SIGMAS,block
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier


def design(root):
    parent = root/'Clock845'
    prior = clock_campaign.protocol(8)
    if read(parent/'plan.json')!=prior:
        raise ValueError('different timing baseline')
    tasks = list(clock_campaign.schedule(prior))
    refs = {}
    for spec,obj in local_replay.collect(parent,tasks,clock_campaign.validate):
        selected = [r for r in obj['rows'] if r['duration']==30 and r['sigma'] in SIGMAS
                    and r['case'] in CASES and r['bound']==.25]
        refs[identifier(spec)] = selected
    code = {f:digest(PROJECT/'airwatch'/(f+'.py')) for f in
            ('motion_clock_trial','motion_clock_campaign','clock_motion')}
    return dict(experiment='motion_clock867',split='development',prior=identifier(prior),
                cases=list(CASES),controls=CONTROL,durations=list(DURATIONS),sigmas=list(SIGMAS),
                methods=list(METHODS),bound_s=.25,code=code,refs=identifier(refs)),tasks,refs


def validate(spec,rows,refs):
    if [(r['case'],r['sigma'],r['duration'],r['method']) for r in rows]!=list(
            product(CASES,SIGMAS,DURATIONS,METHODS)):
        raise ValueError('incomplete timing grid')
    baseline = {(a['case'],a['sigma']):a for a in refs[identifier(spec)]}
    for r in rows:
        c,s = r['case'],r['sigma']
        shift = (-1)**spec['seed']*(.45 if c=='large_clock' else .2 if c in CONTROL else 0.)
        lo,hi,best = r['low_s'],r['high_s'],r['best_s']
        if (r['shift_s']!=shift or type(r['valid'])!=bool
                or not r['valid'] and any(x is not None for x in (lo,hi,best))
                or r['valid'] and not -.25<=lo<=hi<=.25
                or r['valid'] and r['method']!='envelope' and not lo<=best<=hi
                or r['method']=='envelope' and best is not None):
            raise ValueError('unexpected interval')
        if r['duration']==30 and r['method']=='constant' and (c,s) in baseline:
            b = baseline[c,s]
            if (r['valid']!=(b['status']!='inconsistent') or r['valid']
                    and any(not math.isclose(r[k],b[k],abs_tol=1.e-7,rel_tol=0)
                            for k in ('low_s','high_s','best_s'))):
                raise ValueError('30 s baseline changed')
    for i in range(0,len(rows),len(METHODS)):
        arm = rows[i:i+len(METHODS)]
        fits = [r for r in arm[:-1] if r['valid']]
        env = arm[-1]
        if (env['valid']!=bool(fits) or fits and
                (env['low_s']!=min(r['low_s'] for r in fits)
                 or env['high_s']!=max(r['high_s'] for r in fits))):
            raise ValueError('invalid timing envelope')


def run(root,folder,until):
    plan,tasks,refs = design(root)
    fleet = Fleet()
    return local_replay.run(folder,until,plan,tasks,lambda s:list(block(fleet,s)),
                            lambda s,r:validate(s,r,refs))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.root,a.folder,a.until)
