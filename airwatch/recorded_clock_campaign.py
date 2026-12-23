"""Evaluate a fixed-time clock comparison on stored synthetic image tracks."""
import argparse
from datetime import datetime
import math
from pathlib import Path

from flight import Fleet
from . import local_replay
from .cadence_campaign import END,ONSET,fingerprint
from .clock_recorded import CASES,DURATIONS,BOUNDS,HZ,INDEX,block,settings
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier
from .step_replay import verified_clip


def protocol(source,repeats):
    base = read(source/'plan.json')
    if (len(base['clips'])!=24 or not 2<=repeats<=base['repeats'] or repeats%2
            or base['code']!=fingerprint()):
        raise ValueError('incompatible camera study')
    files = ('recorded_clock_campaign','clock_recorded','clock_stream','clock_profile','step_stream',
             'rate_capture','bearing_rate','step_replay','local_replay','reserve_protocol',
             'weather_campaign','recordings')
    code = {'airwatch/'+k+'.py':digest(PROJECT/'airwatch'/(k+'.py')) for k in files}
    return dict(source=identifier(base),clips=base['clips'],experiment='recorded_clock846',
                split='development',repeats=repeats,hz=HZ,cases=list(CASES),durations=list(DURATIONS),
                bounds=list(BOUNDS),index=INDEX,code=code)


def schedule(plan):
    for seed in range(plan['repeats']):
        for name in sorted(plan['clips']):
            yield dict(seed=seed,clip=name)


def validate(spec,rows):
    if [(r['case'],r['duration'],r['bound']) for r in rows]!=list(settings()):
        raise ValueError('missing comparison')
    pairs = {}
    for r in rows:
        c,d,b = r['case'],r['duration'],r['bound']
        link = r['link']
        when = r['decision_s']
        key = c,d
        if (link not in ('unavailable','verified','unknown','wrong')
                or pairs.setdefault(key,(link,when))!=(link,when)
                or (link=='unavailable')!=(when is None)
                or when is not None and not ONSET+d<=when<END):
            raise ValueError('invalid optical eligibility')
        status = r['status']
        usable = status in ('conditional','partial')
        if ((r['valid']!=(usable and link=='verified')) or r['alert'] and not usable
                or usable and link=='unavailable'):
            raise ValueError('invalid fit or timing response')
        width = r['width_s']
        if r['valid']:
            if (not 0<=width<=2*b or not b and r['excludes']
                    or c not in ('mixed','delay') and r['cover']==r['excludes']
                    or not b and c in ('mixed','delay') and r['cover']):
                raise ValueError('bad timing result')
        elif any(r[k] is not None for k in ('width_s','cover','excludes')):
            raise ValueError('timing claim without a verified fit')
        measured = r['valid'] and status=='conditional' and c in ('noisy','delay','mixed','east25','north25','up10')
        if (measured!=(r['error_m'] is not None) or measured!=(r['up_error_m'] is not None)
                or measured and not 0<=r['up_error_m']<=r['error_m']<math.inf):
            raise ValueError('invalid error denominator')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',required=True,type=datetime.fromisoformat)
    p.add_argument('--repeats',type=int,default=12)
    args = p.parse_args()
    plan = protocol(args.source,args.repeats)
    fleet = Fleet()
    def run(spec):
        name = spec['clip']
        return list(block(fleet,verified_clip(args.source,name),name,spec['seed']))
    local_replay.run(args.folder,args.until,plan,schedule(plan),run,validate)
