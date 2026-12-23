"""Bounded development replay of position changes relative to the initial azimuth."""
import argparse
from datetime import datetime
from itertools import product
import math
from pathlib import Path

from flight import Fleet
from . import local_replay
from .dose_trial import CONDITIONS,DELAYS,DIRECTIONS,GRID,METRES,METHODS,measure
from .phase_campaign import protocol as prior
from .phase_inputs import PHASES
from .recordings import MODELS
from .reserve_protocol import PROJECT,digest,identifier


def design():
    plan = prior(8)
    names = ('dose_grid','dose_trial','dose_campaign','rapid_scale','transverse_region')
    code = {f:digest(PROJECT/'airwatch'/(f+'.py')) for f in names}
    tasks = [dict(actor=a,phase=p,seed=i,condition=c,delay_ms=d)
             for i,p,a,c,d in product(range(8),PHASES,MODELS,CONDITIONS,DELAYS)]
    return dict(experiment='dose866',split='development',prior=identifier(plan),code=code,
                hz=5,seconds=9,repeats=8,actors=list(MODELS),phases=list(PHASES),
                conditions=list(CONDITIONS),delays=list(DELAYS),methods=list(METHODS),
                metres=list(METRES),directions=list(DIRECTIONS),tasks=identifier(tasks)),tasks


def validate(spec,obj):
    n = len(GRID)
    g = obj['geometry']
    if (not all(math.isfinite(x) for x in g.values()) or not 0<g['range_m']<math.inf
            or not 0<=g['aspect_deg']<=180 or set(obj['methods'])!=set(METHODS)
            or len(obj['late_error'])!=n or len(obj['late_truth'])!=n
            or any(not 0<=x<math.inf for x in obj['late_error'])):
        raise ValueError('invalid station measurements')
    for (k,d),truth in zip(GRID,obj['late_truth'],strict=True):
        if (not 0<=truth<=d or k=='lateral' and truth!=d or k=='radial' and truth):
            raise ValueError('incorrect projection')
    for r in obj['methods'].values():
        if (type(r['early']) is not bool or set(r)!={'early','first_s','aligned','covered','first_error','late_lower'}
                or any(len(a)!=n for k,a in r.items() if k!='early')):
            raise ValueError('incomplete treatment')
        for j,(k,_) in enumerate(GRID):
            t,e = r['first_s'][j],r['first_error'][j]
            if (type(r['aligned'][j]) is not bool or type(r['covered'][j]) is not bool
                    or not 0<=r['late_lower'][j]<math.inf
                    or (t!=-1. and not .03<=t<9.) or (e!=-1. and not 0<=e<math.inf)
                    or (t==-1.)!=(e==-1.)
                    or r['aligned'][j] and (t==-1. or k in ('radial','control'))):
                raise ValueError('invalid alert')
    for a,b in zip(METHODS,METHODS[1:]):
        x,y = obj['methods'][a],obj['methods'][b]
        if (y['early'] and not x['early'] or
            any((t!=-1. and (s==-1. or t<s)) or (x['covered'][j] and not y['covered'][j])
                or y['late_lower'][j]>x['late_lower'][j]
                for j,(s,t) in enumerate(zip(x['first_s'],y['first_s'],strict=True)))):
            raise ValueError('inconsistent rule nesting')


def run(folder,until):
    plan,tasks = design()
    fleet = Fleet()
    return local_replay.run(folder,until,plan,tasks,lambda s:measure(fleet,s),validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.folder,a.until)
