"""Bounded analytical time-to-discrepancy study over 60-second position ramps."""
import argparse
from datetime import datetime
from itertools import product
import math
from pathlib import Path

from flight import Fleet
from . import local_replay
from .cadence_campaign import fingerprint
from .phase_inputs import PHASES
from .ramp_inputs import AFTER, BEFORE, CASES, CONDITIONS, EYE, FPS, HZ, RATES
from .ramp_monitor import CLOCKS, DURATIONS, METHODS
from .ramp_trial import measure
from .recordings import MODELS
from .reserve_protocol import PROJECT, digest


def protocol():
    code = fingerprint()
    for m in ('ramp_inputs','ramp_monitor','ramp_trial','ramp_campaign','rapid_scale',
              'prior_scatter','transverse_trend','transverse_region','phase_inputs',
              'step_evidence','gap_evidence','recordings','reserve_protocol','local_replay','weather_campaign'):
        path = 'airwatch/'+m+'.py'
        code[path] = digest(PROJECT/path)
    return dict(experiment='ramp860',split='development',actors=list(MODELS),phases=list(PHASES),
                hz=HZ,fps=FPS,before=BEFORE,after=AFTER,eye=EYE.tolist(),bound_s=.25,multiplier=4.,
                repeats=4,conditions=list(CONDITIONS),rates=RATES,cases=list(CASES),clocks=list(CLOCKS),
                durations=list(DURATIONS),methods=list(METHODS),code=code)


def schedule(plan):
    for seed,phase,actor,condition in product(range(plan['repeats']),PHASES,MODELS,CONDITIONS):
        yield dict(phase=phase,actor=actor,condition=condition,seed=seed)


def validate(spec, block):
    sign = (-1)**spec['seed']
    if (block['sign']!=sign or not 0<block['geometry']['range_m']<math.inf
            or not all(map(math.isfinite,block['geometry'].values()))
            or tuple(block['results'])!=CASES):
        raise ValueError('invalid ramp geometry, sign, or interventions')
    previous = {}
    for c,obj in block['results'].items():
        if ([r['method'] for r in obj['positions']]!=list(METHODS)
                or [r['duration'] for r in obj['trends']]!=list(DURATIONS)):
            raise ValueError('incomplete ramp grid')
        for row in obj['positions']:
            k,first = row['method'],row['first']
            if row['measured']!=AFTER*HZ or row['early']!=previous.setdefault(k,row['early']):
                raise ValueError('changed coverage or prehistory')
            if first is not None:
                t = first['time_s']
                if (not 0.<t<AFTER or not 0<=first['transverse_m']<=first['change_m']+1.e-7
                        or not RATES[c]*(t-1./FPS)-1.e-7<=first['change_m']<=RATES[c]*t+1.e-7
                        or not 0<=first['mean_error_m']<math.inf or not 0<=first['current_error_m']<math.inf):
                    raise ValueError('incorrect position outcome')
        for trend in obj['trends']:
            target,rate,d = trend['target'],trend['rate'],trend['duration']
            if (len(target)!=2 or len(rate)!=2 or not all(map(math.isfinite,target+rate))
                    or not math.isclose(math.dist(rate,target),trend['error_mps'],abs_tol=1.e-9)
                    or [(a['clock'],a['method']) for a in trend['alarms']]!=list(product(CLOCKS,METHODS))):
                raise ValueError('incorrect trend output')
            if c.startswith('side') and math.dist(target,[sign*RATES[c],0.])>1.e-7:
                raise ValueError('incorrect lateral target')
            if c in ('noisy','delay','radial25') and math.hypot(*target)>1.e-7:
                raise ValueError('incorrect null target')
            common = {}
            for a in trend['alarms']:
                k = d,a['clock'],a['method']
                t = a['first_s']
                if (a['early']!=previous.setdefault(k,a['early']) or t is None and a['final']
                        or t is not None and not .8<=t<AFTER):
                    raise ValueError('invalid trend decision')
                if a['clock']=='common':
                    common[k[-1]] = a
                else:
                    b = common[k[-1]]
                    if (a['early'] and not b['early'] or a['final'] and not b['final']
                            or t is not None and (b['first_s'] is None or t<b['first_s'])):
                        raise ValueError('clock change allowance advanced detection')


def run(folder,until):
    fleet = Fleet()
    plan = protocol()
    return local_replay.run(folder,until,plan,schedule(plan),lambda s:measure(fleet,s),validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.folder,a.until)
