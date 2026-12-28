"""Verify counts across matched focal and apparent-size interventions."""
import csv
from math import isfinite
from pathlib import Path

from .field_scale import METHODS


def check(root=Path(__file__).resolve().parents[1]/'docs'/'metrics'):
    data={}
    with (root/'size_transfer.csv').open(newline='') as f:
        for row in csv.DictReader(f,strict=True):
            key=tuple(row.pop(k) for k in ('profile','split','eye','focal','method'))
            if key in data:
                raise ValueError('duplicate group')
            r={k:(float(v) if v else None) for k,v in row.items()}
            if any(x is not None and (not isfinite(x) or x<0 and k!='median_signed_pct') for k,x in r.items()):
                raise ValueError('invalid score')
            data[key]=r
    if len(data)!=96:
        raise ValueError('wrong number of groups')
    for model in ('guarded','bundled'):
        for split,n,p in [('development',30,5),('held',25,4)]:
            for eye in ('0','1'):
                first=data[model,split,eye,'recorded','width']
                for focal in ('recorded','scaled'):
                    for method in METHODS:
                        r=data[model,split,eye,focal,method]
                        if not (r['recordings']==n==r['no_pair']+r['sparse']+r['short']+r['evaluated_recordings']
                                and r['scheduled']==131*n and r['passages']==p>=r['evaluated_passages']
                                and r['intervals']<=r['evaluation']<=r['observed']<=r['scheduled']
                                and r['broadside']+r['oblique']==r['evaluation']):
                            raise ValueError('invalid counts')
                        for k in ('observed','short','no_pair','sparse','evaluation','intervals',
                                  'evaluated_recordings','evaluated_passages','broadside','oblique'):
                            if first[k]!=r[k]:
                                raise ValueError('changed inputs')
                        for stat,denom in [('median_abs_pct','evaluation'),('oblique_abs_pct','oblique'),
                                 ('broadside_abs_pct','broadside'),('median_growth_abs_per_s','intervals')]:
                            if (r[stat] is None)!=(r[denom]==0):
                                raise ValueError('invalid empty group')
    pairs={}
    with (root/'size_pairs.csv').open(newline='') as f:
        for r in csv.DictReader(f,strict=True):
            key=tuple(r.pop(k) for k in ('eye','focal','angle','support','profile'))
            if key in pairs:
                raise ValueError('duplicate paired range group')
            pairs[key]={k:float(v) for k,v in r.items()}
    if len(pairs)!=56:
        raise ValueError('unexpected paired coverage')
    for (eye,z,angle,subset,p),r in pairs.items():
        if (not 0<=r['over20']<=r['exposures'] or not 0<r['passages']<=r['recordings']<=r['exposures']
                or not all(isfinite(v) and v>=0 for v in r.values())):
            raise ValueError('invalid paired range count')
        if angle=='all':
            base=data[p,'held',eye,z,'width_trend']
            if subset=='own' and (r['exposures']!=base['evaluation'] or r['median_abs_pct']!=base['median_abs_pct']):
                raise ValueError('width trend release changed')
            members=[v for (a,b,c,d,e),v in pairs.items() if (a,b,d,e)==(eye,z,subset,p) and c!='all']
            if any(sum(v[k] for v in members)!=r[k] for k in ('exposures','over20')):
                raise ValueError('angle subtotal mismatch')
        if subset=='common':
            if any(pairs[eye,z,angle,'common','guarded'][k]!=r[k] for k in
                   ('exposures','recordings','passages','median_range_m')):
                raise ValueError('changed paired observations')
    return len(data)+len(pairs)


if __name__=='__main__':
    print('Verified',check(),'size transfers')
