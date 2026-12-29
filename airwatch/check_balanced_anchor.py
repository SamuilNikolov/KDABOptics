"""Check balanced summaries and reproduce pooled controls from the previous table."""
import csv
from math import isfinite

from .balanced_anchor import FIELDS,SCOPES,WEIGHTS
from .check_bounded_anchor import KEYS,METHODS,PROFILES,ROOT,table


def check(root=ROOT):
    prior=table(root/'bounded_anchor.csv',KEYS)
    data={}
    with (root/'balanced_anchor.csv').open(newline='') as f:
        for row in csv.DictReader(f,strict=True):
            key=tuple(row.pop(k) for k in ('scope','profile','method','weighting'))
            if key in data or None in row or None in row.values():
                raise ValueError('duplicate or malformed record')
            data[key]=row
    if len(data)!=96:
        raise ValueError('incomplete grid')
    for scope in SCOPES:
        for profile in PROFILES:
            for unit in WEIGHTS:
                for method in METHODS:
                    row=data[scope,profile,method,unit]
                    old=prior[profile,method,'all','all']
                    base=data[scope,profile,'anchor',unit]
                    reference=data[scope,'guarded' if scope=='across' else profile,'anchor','draw']
                    if any(row[k]!=reference[k] for k in ('recordings','usable')) or not (
                            int(row['scheduled'])==14080 and int(row['passages'])==9 and int(row['seeds'])==5
                            and 9<=int(row['recordings'])<=55
                            and int(row['recordings'])<=int(row['usable'])<=old['shared_usable']):
                        raise ValueError('different support')
                    x={k:float(row[k]) for k in (*FIELDS,'delta_m','omit_min_m','omit_max_m')}
                    if not (all(map(isfinite,x.values())) and abs(x['bias_m'])<=x['mae_m']+1e-8
                            and 0<=x['false_zero']<=1 and x['omit_min_m']<=x['omit_max_m']
                            and abs(x['mae_m']-float(base['mae_m'])-x['delta_m'])<2e-8
                            and all(0<=x[s+'15']<=x[s+'25']<=x[s+'40']<=1 for s in ('minus','plus'))):
                        raise ValueError('invalid estimate')
                    if method=='anchor' and (x['omit_min_m'] or x['omit_max_m']):
                        raise ValueError('nonzero reference')
                    if (scope,unit)==('within','draw'):
                        n=old['shared_usable']
                        if int(row['usable'])!=n:
                            raise ValueError('unmatched histories')
                        for field in FIELDS:
                            key={'false_zero':'false_direction','mae_m':'radio_mae_m',
                                 'bias_m':'radio_bias_m'}.get(field,field)
                            val=old['shared_'+key]
                            if abs(x[field]-(val if field.endswith('_m') else val/n))>5.1e-7:
                                raise ValueError('pooled estimate mismatch')
    return len(data)


if __name__=='__main__':
    print('Checked',check(),'weighting comparisons')
