"""Bounded 5 Hz development replay under original and stressed report conditions."""
import argparse
from datetime import datetime
from itertools import product
import math
from pathlib import Path

from flight import Fleet
from . import local_replay,memory_trial
from .persistent_support import POLICIES
from .reserve_protocol import PROJECT,digest,identifier
from .stress_noise import STRESS
from .sustained_trial import GRID,FIELDS,FOLLOW_S,base,measure


def design(root):
    previous,old,refs = memory_trial.design(root)
    tasks = old+[dict(s,condition=c) for s,c in product(old,STRESS)
                 if s['condition']=='matched' and s['delay_ms']==0]
    files = ('persistent_support','sustained_trial','sustained_grid','sustained_campaign',
             'stress_noise','memory_scale','memory_trial','dose_trial','dose_grid','phase_inputs',
             'local_replay')
    code = {k:digest(PROJECT/'airwatch'/(k+'.py')) for k in files}
    return dict(experiment='sustained874',split='development',baseline=previous['prior'],
                tasks=identifier(tasks),grid=[list(g) for g in GRID],follow_s=FOLLOW_S,code=code,
                stress={k:list(v) for k,v in STRESS.items()},
                policies={k:list(v) for k,v in POLICIES.items()}),tasks,refs


def validate(spec,data,refs):
    if set(data)!=set(POLICIES):
        raise ValueError('missing policies')
    if spec['condition'] not in STRESS:
        original = base(memory_trial.reference(spec,refs))
        for method,ref in original.items():
            if any(data[method][k]!=ref[k] for k in ('early',*FIELDS)):
                raise ValueError('different original timing or signed error')
    for method,r in data.items():
        if (type(r['early']) is not bool or any(len(v)!=len(GRID) for k,v in r.items() if k!='early')
                or data['peak']['early'] and not r['early']):
            raise ValueError('incomplete arm')
        for i,(d,x) in enumerate(GRID):
            t = r['first_s'][i]
            u = r['follow_s'][i]
            z = data['peak']['first_s'][i]
            if (t!=-1. and not 0<=t<9. or u!=-1. and (t<0 or not t+2.16<=u<9.)
                    or z!=-1. and not 0<=t<=z or r['peak_supported'][i]!=(t==z and t>=0)
                    or r['still_active'][i] and u<0 or r['aligned'][i] and (t<0 or d in ('radial','control'))
                    or any(type(r[k][i]) is not bool for k in ('aligned','peak_supported','still_active'))):
                raise ValueError('inconsistent timing')
            for k in ('first_error','instant_error','first_estimate','actual','follow_error','follow_estimate'):
                a = r[k][i]
                if ((a!=-1.)!=((u if k.startswith('follow') else t)>=0)
                        or a!=-1. and not 0<=a<math.inf):
                    raise ValueError('mismatched estimate availability')
            if t>=0 and (r['actual'][i]>x+1.e-6 or
                    abs(r['actual'][i]-r['first_estimate'][i])>r['instant_error'][i]+2.e-6):
                raise ValueError('wrong instantaneous reference')


def run(root,folder,until):
    plan,tasks,refs = design(root)
    fleet = Fleet()
    return local_replay.run(folder,until,plan,tasks,lambda s:measure(fleet,s),lambda s,r:validate(s,r,refs))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.root,a.folder,a.until)
