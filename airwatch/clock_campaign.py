"""Run matched analytical timing and spatial-error comparisons under a hard local deadline."""
import argparse
from datetime import datetime
import math
from pathlib import Path

from flight import Fleet
from . import local_replay
from .cadence_campaign import fingerprint
from .clock_trial import BOUNDS,CASES,DURATIONS,HZ,SIGMAS,SPAN,measure,settings
from .phase_inputs import EYE,FPS,PHASES
from .recordings import MODELS
from .reserve_protocol import PROJECT,digest


def protocol(repeats):
    if not 2<=repeats<=20 or repeats%2:
        raise ValueError('expected even repeat count from 2 to 20')
    code = fingerprint()
    for name in ('clock_campaign','clock_trial','clock_profile','phase_inputs','bearing_rate',
                 'local_replay','reserve_protocol','weather_campaign','recordings'):
        file = 'airwatch/'+name+'.py'
        code[file] = digest(PROJECT/file)
    return dict(experiment='clock845',split='development',actors=list(MODELS),phases=list(PHASES),
                durations=list(DURATIONS),sigmas=list(SIGMAS),bounds=list(BOUNDS),cases=list(CASES),
                repeats=repeats,eye=EYE.tolist(),fps=FPS,hz=HZ,span=SPAN,code=code)


def schedule(plan):
    for seed in range(plan['repeats']):
        for phase in PHASES:
            for actor in MODELS:
                yield dict(actor=actor,phase=phase,seed=seed)


def validate(spec,obj):
    rows = obj['rows']
    if obj['sign']!=(-1)**spec['seed'] or obj['reference']['range_m']<=0:
        raise ValueError('invalid sign or range')
    if [(r['sigma'],r['case'],r['duration'],r['bound']) for r in rows]!=list(settings()):
        raise ValueError('missing or reordered comparisons')
    for r in rows:
        conditional = r['status']=='conditional'
        valid = r['status']!='inconsistent'
        lo,hi,d = r['low_s'],r['high_s'],r['bound']
        shift = obj['sign']*dict(clock=.2,mixed=.2,large_clock=.45).get(r['case'],0.)
        if (r['status'] not in ('partial','conditional','inconsistent') or shift!=r['shift_s']
                or not -d<=lo<=r['best_s']<=hi<=d or not -d<=r['clock_only_s']<=d
                or not 1<=r['scatter']<math.inf or not 0<=r['position_score']<math.inf
                or (r['scatter']<=4.)!=valid
                or r['position']!=(valid and r['position_score']>=4.)
                or r['excludes_zero']!=(valid and (lo>0. or hi<0.))):
            raise ValueError('invalid clock fit')
        error = conditional and r['case'] not in ('radial150','drift2')
        if (error!=(r['error_m'] is not None) or error!=(r['up_error_m'] is not None)
                or error and not 0<=r['up_error_m']<=r['error_m']<math.inf):
            raise ValueError('unexpected translation measurement')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',required=True,type=datetime.fromisoformat)
    p.add_argument('--repeats',type=int,default=8)
    args = p.parse_args()
    plan = protocol(args.repeats)
    fleet = Fleet()
    local_replay.run(args.folder,args.until,plan,schedule(plan),lambda spec:measure(fleet,spec),validate)
