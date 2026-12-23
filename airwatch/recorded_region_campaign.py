"""Bounded development replay of uncertainty regions on recorded optical observations."""
import argparse
from datetime import datetime
from itertools import product
import math
from pathlib import Path

from flight import Fleet
from . import local_replay
from .cadence_campaign import END,ONSET,fingerprint
from .recorded_region import CASES,HZ,METHODS,block
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier
from .step_replay import verified_clip

STATES = ('verified','unknown','wrong','calibrating','warming_up','no_bearing',
          'outside_geometry','invalid_position','late')
ERRORS = ('low_failures','high_failures','uncovered')
LATE = ('late_truth_m','late_lower_m','late_upper_m','late_error_m','late_inflation')


def protocol(source,repeats):
    base = read(source/'plan.json')
    if (len(base['clips'])!=24 or not 2<=repeats<=base['repeats'] or repeats%2
            or base['code']!=fingerprint()):
        raise ValueError('incompatible camera study')
    files = ('recorded_region_campaign','recorded_region','region_stream','transverse_region',
             'prior_scatter','residual_scale','clock_recorded','step_stream','gap_evidence',
             'step_evidence','step_replay','local_replay','reserve_protocol','weather_campaign','recordings')
    code = {'airwatch/'+k+'.py':digest(PROJECT/'airwatch'/(k+'.py')) for k in files}
    return dict(source=identifier(base),clips=base['clips'],experiment='recorded_region848',
                split='development',repeats=repeats,hz=HZ,cases=list(CASES),
                methods=list(METHODS),multiplier=4.,bound=.25,code=code)


def schedule(plan):
    for seed in range(plan['repeats']):
        for name in sorted(plan['clips']):
            yield dict(seed=seed,clip=name)


def validate(spec,rows):
    if [(r['case'],r['method']) for r in rows]!=list(product(CASES,METHODS)):
        raise ValueError('missing interval comparison')
    early = {}
    for r in rows:
        c,m = r['case'],r['method']
        counts = r['counts']
        n = counts.get('verified',0)
        if (set(counts)-set(STATES+ERRORS) or any(type(v)!=int or v<0 for v in counts.values())
                or sum(counts.get(s,0) for s in STATES)!=45
                or not counts.get('low_failures',0)+counts.get('high_failures',0)<=counts.get('uncovered',0)<=n
                or not 0<=r['late_n']<=min(n,20)):
            raise ValueError('bad region counts')
        if (r['early']!=early.setdefault(m,r['early'])
                or r['raw_s'] is not None and not 0<=r['raw_s']<END-ONSET
                or r['verified_s'] is not None and (not n or r['raw_s']!=r['verified_s'])):
            raise ValueError('inconsistent response')
        if r['late_n']:
            if (not all(0<=r[k]<math.inf for k in LATE) or r['late_lower_m']>r['late_upper_m']
                    or not 1.<=r['late_inflation']<=4.
                    or c in ('delay','noisy','radial150') and r['late_truth_m']>1.e-7):
                raise ValueError('invalid late error summary')
        elif any(r[k] is not None for k in LATE):
            raise ValueError('unavailable comparisons received estimates')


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
