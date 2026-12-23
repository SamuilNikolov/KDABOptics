"""Development sensitivity grid over analytical single-aircraft bearings. No future split here."""
import argparse
from datetime import datetime
from math import isclose
from pathlib import Path

from flight import Fleet
from . import local_replay
from .cadence_campaign import RATES,fingerprint
from .phase_inputs import CASES,CONDITIONS,PHASES,EYE,END,BEGIN,FPS,scenario
from .phase_replay import block
from .recordings import MODELS
from .reserve_protocol import PROJECT,digest


def protocol(repeats):
    if not 2<=repeats<=20 or repeats%2:
        raise ValueError('use an even number of repeats from 2 to 20')
    code = fingerprint()
    for name in ('phase_campaign','phase_inputs','phase_replay','gap_evidence','step_evidence',
                 'prior_scatter','local_replay','reserve_protocol','weather_campaign','recordings'):
        file = 'airwatch/'+name+'.py'
        code[file] = digest(PROJECT/file)
    return dict(experiment='phase840',split='development',actors=list(MODELS),phases=list(PHASES),
                conditions=list(CONDITIONS),rates=list(RATES),cases=list(CASES),repeats=repeats,
                eye=EYE.tolist(),fps=FPS,begin=BEGIN,end=END,code=code)


def schedule(plan):
    for seed in range(plan['repeats']):
        for i,phase in enumerate(PHASES):
            for j,actor in enumerate(MODELS):
                for k in range(len(RATES)):
                    hz = RATES[(i+j+k+seed)%len(RATES)]
                    for l in range(len(CONDITIONS)):
                        condition = CONDITIONS[(l+seed+i+j+k)%len(CONDITIONS)]
                        yield dict(actor=actor,phase=phase,hz=hz,seed=seed,condition=condition)


def measure(fleet,spec):
    scene = scenario(fleet,**spec)
    sign = (-1)**spec['seed']
    return dict(reference=scene.reference,sign=sign,rows=list(block(scene,spec['hz'],sign)))


def validate(spec,obj):
    rows = obj['rows']
    if obj['sign']!=(-1)**spec['seed'] or [r['case'] for r in rows]!=list(CASES):
        raise ValueError('incomplete or reordered interventions')
    ref = obj['reference']
    if (not 0<=ref['heading_deg']<360 or not 0<=ref['aspect_deg']<=180 or ref['range_m']<=0
            or abs(ref['height_above_eye_m'])>ref['range_m'] or ref['speed_mps']<0):
        raise ValueError('invalid reference geometry')
    for name in ('step','adaptive','optical','scaled'):
        if len({r['early_'+name] for r in rows})!=1:
            raise ValueError('intervention affected prehistory')
    for r in rows:
        c = r['case']
        expected = dict(noisy=0.,side5=5.,side10=10.,side25=25.,up10=10.,north25=25.,east25=25.,
                        radial150=150.)
        if (not 0<=r['transverse_m']<=r['expected_m']+1.e-7
                or c in expected and not isclose(r['expected_m'],expected[c],abs_tol=1.e-7)
                or c=='radial150' and r['transverse_m']>1.e-7):
            raise ValueError('wrong injected displacement')
        for name in ('step','adaptive','optical','scaled'):
            t = r[name+'_s']
            if t is not None and not 0<=t<END:
                raise ValueError('decision outside horizon')
        for name in ('step','adaptive'):
            aligned = r[name+'_aligned']
            error = r[name+'_error_m']
            up = r[name+'_vertical_m']
            if (aligned!=(error is not None) or aligned!=(up is not None)
                    or aligned and (r[name+'_s'] is None or not 0<=up<=error+1.e-7)
                    or not aligned and (r[name+'_support'] or r[name+'_scale'] is not None)):
                raise ValueError('inconsistent step measurement')
        if r['adaptive_s'] is not None and (r['step_s'] is None or r['step_s']>r['adaptive_s']):
            raise ValueError('scale adjustment created an earlier step peak')


def run(folder,until,repeats):
    plan = protocol(repeats)
    fleet = Fleet()
    return local_replay.run(folder,until,plan,schedule(plan),lambda spec:measure(fleet,spec),validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',required=True,type=datetime.fromisoformat)
    p.add_argument('--repeats',type=int,default=4)
    args = p.parse_args()
    run(args.folder,args.until,args.repeats)
