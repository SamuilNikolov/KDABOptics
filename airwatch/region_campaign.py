"""Development-only single-aircraft coverage and detection study on analytical rays."""
import argparse
from datetime import datetime
from itertools import product
import math
from pathlib import Path

from flight import Fleet
from . import local_replay
from .phase_campaign import protocol as phase_plan
from .phase_inputs import CASES,CONDITIONS,PHASES,scenario
from .recordings import MODELS
from .region_trial import HZ,METHODS,BOUNDS,block
from .reserve_protocol import PROJECT,digest


def protocol(repeats):
    if repeats!=8:
        raise ValueError('expected four calibration and four diagnostic repeats')
    plan = phase_plan(repeats)
    for name in ('region_trial','region_campaign','residual_scale','transverse_region'):
        file = 'airwatch/'+name+'.py'
        plan['code'][file] = digest(PROJECT/file)
    return dict(plan,experiment='region847',rates=[HZ],methods=list(METHODS),bounds=list(BOUNDS),
                calibration=[0,1,2,3],diagnostic=[4,5,6,7],multiplier=4.,quantile=.95)


def schedule(plan):
    for seed,phase,actor,condition in product(range(plan['repeats']),PHASES,MODELS,CONDITIONS):
        yield dict(phase=phase,actor=actor,condition=condition,seed=seed,hz=HZ)


def measure(fleet,spec):
    scene = scenario(fleet,**spec)
    return list(block(scene,(-1)**spec['seed']))


def validate(spec,rows):
    if [(r['case'],r['bound'],r['method']) for r in rows]!=list(product(CASES,BOUNDS,METHODS)):
        raise ValueError('incomplete or reordered comparisons')
    index = {}
    for r in rows:
        c,b,m = r['case'],r['bound'],r['method']
        index[c,b,m] = r
        if any(not 0<=r[k]<math.inf for k in ('peak','required','late_truth_m','late_error_m',
                                               'late_scale_m','late_lower_m','late_upper_m')):
            raise ValueError('invalid distance or score')
        if (not 0<=r['low_failures']<=r['violations']<=45 or r['high_failures']<0
                or r['low_failures']+r['high_failures']>r['violations']
                or (r['required']>4.)!=(r['violations']>0)
                or (r['peak']>4.)!=(r['first_s'] is not None)
                or r['first_s'] is not None and not .2<=r['first_s']<9.
                or not 1.<=r['initial_scale']<=4. or not 1.<=r['final_scale']<=4.
                or r['late_lower_m']>r['late_upper_m'] or r['late_scale_m']<=0.):
            raise ValueError('inconsistent region summary')
        if c in ('noisy','delay','radial150') and (r['late_truth_m']>1.e-7 or r['peak']>r['required']+1.e-7):
            raise ValueError('negative control changed')
        fixed = index[c,0.,m]
        base = index[c,b,'nominal']
        if (r['initial_scale']!=index['noisy',b,m]['initial_scale']
                or any(r[k]!=base[k] for k in ('late_error_m','late_truth_m'))
                or any(r[k]!=fixed[k] for k in ('initial_scale','final_scale','late_scale_m'))
                or any(r[k]>min(fixed[k],base[k])+1.e-7 for k in ('required','peak','late_lower_m'))
                or r['late_upper_m']+1.e-7<max(fixed['late_upper_m'],base['late_upper_m'])):
            raise ValueError('mispaired estimates or a shrinking uncertainty region')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',required=True,type=datetime.fromisoformat)
    args = p.parse_args()
    plan = protocol(8)
    fleet = Fleet()
    local_replay.run(args.folder,args.until,plan,schedule(plan),lambda spec:measure(fleet,spec),validate)
