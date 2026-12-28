"""Reconcile signed displacement diagnostics with the original 55 recordings per model."""
import csv
from math import isfinite

from .check_weather_grid import PROFILES,ROOT,SKIES
from .check_view_votes import TYPES
from .directional_error import OFFSETS,RULES


def check(root=ROOT):
    with (root/'weather_grid_scores.csv').open(newline='') as f:
        prior={(r['profile'],r['weather']):r for r in csv.DictReader(f) if r['grouping']=='all'}
    data={}
    means=('bias_m','mae_m','span_m')
    with (root/'directional_error.csv').open(newline='') as f:
        for row in csv.DictReader(f,strict=True):
            key=tuple(row.pop(k) for k in ('profile','method','grouping','value'))
            if key in data or None in row or None in row.values():
                raise ValueError('duplicate or malformed summary')
            data[key]={k:((float(v) if v else None) if k in means else int(v)) for k,v in row.items()}
    if len(data)!=176:
        raise ValueError('incomplete summary')
    for (p,m,g,k),r in data.items():
        n=r['usable']
        base=data[p,'paired',g,k]
        if not (all(x is None or isfinite(x) and (col=='bias_m' or x>=0) for col,x in r.items())
                and n+r['early_short']+r['late_short']==r['scheduled']==256*r['recordings']
                and r['inside']+r['ahead']+r['behind']<=n
                and r['supported_passages']<=r['passages']<=r['recordings']
                and all(r[col]==base[col] for col in ('usable','early_short','late_short','supported_passages'))
                and all((r[col] is None)==(n==0) for col in means)):
            raise ValueError('invalid support')
        if n and (abs(r['bias_m'])>r['mae_m']+.000002 or
                  (m=='perfect_time' and r['span_m']!=0) or
                  (m=='held_out' and r['span_m']!=base['span_m'])):
            raise ValueError('inconsistent error metric')
        for direction in ('plus','minus'):
            counts=[r[direction+str(x)] for x in OFFSETS]
            if sorted(counts)!=counts or counts[-1]>n:
                raise ValueError('nonmonotonic response')
        if g=='sky' and m=='paired':
            ref=prior[p,k]
            if (any(r[x]!=int(ref[x]) for x in ('usable','minus40','plus40'))
                    or r['ahead']+r['behind']!=int(ref['false_direction'])):
                raise ValueError('inconsistent original radio outcome')
    for p in PROFILES:
        for m in RULES:
            total=data[p,m,'all','all']
            if total['recordings']!=55 or total['passages']!=9:
                raise ValueError('wrong cohort')
            for name,values in [('sky',SKIES),('aircraft',TYPES)]:
                parts=[data[p,m,name,k] for k in values]
                for k,v in total.items():
                    if k in means:
                        score=sum((r[k] or 0.)*r['usable'] for r in parts)/total['usable']
                        if abs(score-v)>.0000011:
                            raise ValueError('inconsistent weighted means')
                    elif k not in ('passages','supported_passages') and sum(r[k] for r in parts)!=v:
                        raise ValueError('bad count')
    return len(data)


if __name__=='__main__':
    print('Verified',check(),'directional groups')
