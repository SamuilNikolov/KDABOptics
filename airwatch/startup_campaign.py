"""Time-limited optical control replay over whole synthetic circuits."""
import argparse
from datetime import datetime
from itertools import product
from pathlib import Path

from flight import Fleet
from . import local_replay
from .cadence_campaign import fingerprint
from .phase_inputs import EYE,FPS
from .reserve_protocol import PROJECT,digest
from .startup_controls import CONDITIONS,HZ,POLICIES,STAGES,evaluate,packets


def protocol(fleet,repeats):
    if not 1<=repeats<=100:
        raise ValueError('bad circuit repeats')
    code = fingerprint()
    for name in ('startup_campaign','startup_controls','startup_region','transverse_region',
                 'residual_scale','phase_inputs','gap_evidence','step_evidence','prior_scatter',
                 'local_replay','reserve_protocol','weather_campaign'):
        file = 'airwatch/'+name+'.py'
        code[file] = digest(PROJECT/file)
    periods = {a:v['period'] for a,v in fleet.info.items()}
    if len(periods)!=5 or sum(periods.values())!=3720:
        raise ValueError('unexpected circuit roster')
    return dict(experiment='startup853',split='development',hz=HZ,periods=periods,repeats=repeats,
                conditions=list(CONDITIONS),policies=list(POLICIES),code=code,
                fps=FPS,eye=EYE.tolist(),bound=.25,multiplier=4.)


def schedule(plan):
    for seed,a,c in product(range(plan['repeats']),sorted(plan['periods']),CONDITIONS):
        yield dict(actor=a,seed=seed,condition=c)


def validate(spec,rows,periods):
    n = periods[spec['actor']]*HZ
    if [r['policy'] for r in rows]!=list(POLICIES):
        raise ValueError('unexpected startup policies')
    interrupted = spec['condition'] in ('interrupted','interrupted_noisy','combined')
    expected = n-10*(n//100) if interrupted else n-5
    base = rows[0]
    for r in rows:
        policy = r['policy']
        if (r['packets']!=n or r['opportunities']!=expected
                or not 0<=r['clusters']<=r['episodes']<=r['active']<=r['measured']<=expected
                or bool(r['episodes'])!=bool(r['clusters']) or bool(r['episodes'])!=bool(r['active'])
                or sum(r[s] for s in STAGES)!=r['measured']
                or sum(r[s+'_starts'] for s in STAGES)!=r['episodes']
                or any(not 0<=r[s+'_starts']<=r[s] for s in STAGES)):
            raise ValueError('inconsistent optical exposure')
        for stage in STAGES:
            withheld = (policy=='minimum' and stage!='ready' or policy=='roughness' and stage=='cold')
            if r[stage]!=(0 if withheld else base[stage]):
                raise ValueError('wrong calibration support')
        if r['active']>base['active']:
            raise ValueError('inflation increased active samples')
    for a,b in zip(rows[3:],rows[4:]):
        if a['active']<b['active']:
            raise ValueError('higher cold threshold increased alerts')


def run(folder,until,repeats):
    fleet = Fleet()
    plan = protocol(fleet,repeats)
    return local_replay.run(folder,until,plan,schedule(plan),lambda s:evaluate(packets(fleet,**s)),
                            lambda s,r:validate(s,r,plan['periods']))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--repeats',type=int,default=20)
    args = p.parse_args()
    run(args.folder,args.until,args.repeats)
