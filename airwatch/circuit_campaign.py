"""Measure control response over full KDAB circuits, with paired noise repeats."""
import argparse
from datetime import datetime
from pathlib import Path

from flight import Fleet
from . import local_replay
from .cadence_campaign import RATES,fingerprint
from .circuit_controls import CONDITIONS,PHASES,WARMUP,controls,evaluate,phase
from .gap_evidence import limits
from .reserve_protocol import PROJECT,digest


def protocol(fleet,repeats):
    if not 1<=repeats<=100:
        raise ValueError('invalid repeat count')
    code = fingerprint()
    for name in ('circuit_campaign','circuit_controls','gap_evidence','step_evidence',
                 'prior_scatter','local_replay','reserve_protocol','weather_campaign'):
        file = 'airwatch/'+name+'.py'
        code[file] = digest(PROJECT/file)
    tracks = {a:{'period':v['period'],'events':v['events']} for a,v in fleet.info.items()}
    if len(tracks)!=5 or sum(v['period'] for v in tracks.values())!=3720:
        raise ValueError('unexpected circuit roster')
    return dict(conditions=list(CONDITIONS),rates=list(RATES),orders=[1,2],repeats=repeats,
                warmup=WARMUP,tracks=tracks,code=code,experiment='circuits839')


def schedule(plan):
    for seed in range(plan['repeats']):
        for i,actor in enumerate(sorted(plan['tracks'])):
            for j in range(len(RATES)):
                hz = RATES[(i+seed+j)%len(RATES)]
                for k in range(len(CONDITIONS)):
                    condition = CONDITIONS[(k+seed+i+j)%len(CONDITIONS)]
                    yield dict(seed=seed,actor=actor,hz=hz,condition=condition)


def validate(spec,rows,tracks):
    info = tracks[spec['actor']]
    hz = spec['hz']
    n = hz*info['period']
    if [(r['order'],r['budget']) for r in rows]!=[(m,g) for m in (1,2) for g in limits(hz)]:
        raise ValueError('incomplete detector arms')
    if len({(r['valid'],r['invalid']) for r in rows})!=1:
        raise ValueError('unequal packet exposure')
    tested = {}
    for r in rows:
        if (r['seconds']!=info['period'] or not 0<=r['invalid']<=n or not 0<=r['valid']<=n
                or r['valid']+r['invalid']>n
                or spec['condition']!='missing' and r['valid']+r['invalid']!=n
                or r['invalid']!=(4*n//60 if spec['condition']=='invalid_fix' else 0)):
            raise ValueError('bad sample counts')
        if (not 0<=r['cold_alarms']<=r['adjusted']<=r['alarms']<=r['raw']<=r['tested']<=r['valid']
                or not 0<=r['calibrated']<=r['tested']
                or r['cold_alarms']>r['tested']-r['calibrated']
                or r['alarms']-r['cold_alarms']>r['calibrated']):
            raise ValueError('bad decision counts')
        if (set(r['phases'])-set(PHASES) or any(v<=0 for v in r['phases'].values())
                or sum(r['phases'].values())!=r['alarms'] or len(r['examples'])!=min(3,r['alarms'])):
            raise ValueError('bad phase or example counts')
        for e in r['examples']:
            if (not 0<=e['decision_s']<r['seconds'] or e['onset_s']>=e['decision_s']
                    or not 0<e['bracket_s']<=r['budget']/hz
                    or phase(info,e['onset_s'])!=e['phase']
                    or not 5<=e['time_score']<=e['score']+1.e-8
                    or not 0<=e['adjusted_score']<=e['time_score']
                    or e['prior'] is not None and not 1<=e['prior']<=4):
                raise ValueError('invalid recorded alarm')
        exposure = r['tested'],r['calibrated']
        if tested.setdefault(r['budget'],exposure)!=exposure:
            raise ValueError('different measurement opportunities by order')
        if r['budget']>1.5 and any(r[k]<previous[k] for k in
                ('tested','calibrated','raw','alarms','adjusted','cold_alarms')):
            raise ValueError('non-nested alarm counts')
        previous = r


def run(folder,until,repeats):
    fleet = Fleet()
    plan = protocol(fleet,repeats)

    def measure(spec):
        packets = controls(fleet,**spec)
        return evaluate(packets,fleet.info[spec['actor']],spec['hz'])

    return local_replay.run(folder,until,plan,schedule(plan),measure,
                            lambda spec,rows:validate(spec,rows,plan['tracks']))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',required=True,type=datetime.fromisoformat)
    p.add_argument('--repeats',type=int,default=10)
    args = p.parse_args()
    run(args.folder,args.until,args.repeats)
