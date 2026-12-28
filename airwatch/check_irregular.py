"""Check the timing comparison against earlier exposure results, including missing cases."""
import csv
from math import isfinite
from pathlib import Path

from .irregular_clocks import SCENES
from .elapsed_transfer import RULES

ROOT=Path(__file__).resolve().parents[1]/'docs'/'metrics'


def check(root=ROOT):
    with (root/'frame_witness.csv').open(newline='') as f:
        reference={r['mode']:r for r in csv.DictReader(f)
                   if r['scene']=='nominal' and r['method']=='tag'}
    data={}
    with (root/'irregular_clocks.csv').open(newline='') as f:
        for row in csv.DictReader(f,strict=True):
            key=tuple(row.pop(k) for k in ('mode','scene','method'))
            if key in data:
                raise ValueError('duplicate timing release')
            for field in ('mean_span_m','midpoint_mae_m'):
                x=row.pop(field)
                if (int(row['usable'])==0)!=(x=='') or x and (not isfinite(float(x)) or float(x)<0):
                    raise ValueError('missing or invalid interval metric')
            data[key]={k:int(v) for k,v in row.items()}
    if len(data)!=144:
        raise ValueError('incomplete timing release')
    for worker in ('fifo','latest','stride20'):
        nominal=data[worker,'regular','wall']
        if any(nominal[k]!=int(reference[worker][k]) for k in
               ('usable','early_short','late_short','inside','unresolved','false_direction','minus40','plus40')):
            raise ValueError('earlier control does not match')
        for scene in SCENES:
            for method in RULES:
                r=data[worker,scene,method]
                n=r['usable']
                if not (min(r.values())>=0 and n+r['early_short']+r['late_short']==r['scheduled']==3072
                        and r['inside']+r['unresolved']+r['false_direction']==n
                        and r['minus25']<=r['minus40']<=n and r['plus25']<=r['plus40']<=n
                        and r['reversed40']<=r['false_direction']<=n
                        and r['bad_clock']<=min(n,r['outside_samples']) and n<=nominal['usable']
                        and r['outside_samples']<=r['timed_samples'] and 6*n<=r['timed_samples']
                        and r['timed_samples']+r['abstained_samples']==nominal['timed_samples']):
                    raise ValueError('inconsistent release counts')
                if scene=='irregular' and method!='ordinal' and r!=data[worker,'regular',method]:
                    raise ValueError('intervention leaked into unaffected clocks')
                if scene=='regular' and r['outside_samples']:
                    raise ValueError('unbounded regular timing')
                if method=='wall' and scene not in ('wall_reset','dual_reset','shared_bias') and r!=nominal:
                    raise ValueError('wall stamp changed')
                if scene in ('blackout','dual_reset','wall_reset','timer_reset') and method=='pulse' and n:
                    raise ValueError('decision despite pulse blackout')
    return len(data)


if __name__=='__main__':
    print('Verified',check(),'clock groups')
