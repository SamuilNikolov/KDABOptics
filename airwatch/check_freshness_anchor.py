"""Check the matched timing table against the independent optical replay."""
import csv
from math import isfinite

from .check_bounded_anchor import KEYS,METHODS,PROFILES,ROOT,table
from .freshness_summary import COLUMNS


def check(root=ROOT):
    original=table(root/'bounded_anchor.csv',KEYS)
    with (root/'balanced_anchor.csv').open(newline='') as f:
        pooled={(r['scope'],r['profile'],r['method']):r for r in csv.DictReader(f)
                if r['weighting']=='draw'}
    data={}
    with (root/'freshness_anchor.csv').open(newline='') as f:
        for row in csv.DictReader(f,strict=True):
            key=tuple(row.pop(k) for k in ('scope','profile','method','extra_ms','clock'))
            if key in data or None in row or None in row.values():
                raise ValueError('duplicate or broken group')
            r={k:(float(v) if k.endswith('_m') else int(v)) for k,v in row.items()}
            if any(not isfinite(v) or k!='bias_m' and v<0 for k,v in r.items()):
                raise ValueError('invalid measurement')
            data[key]=r
    if len(data)!=480:
        raise ValueError('missing results')
    for scope in ('within','across'):
        for p in PROFILES:
            for m in METHODS:
                ref=pooled[scope,p,m]
                old=original[p,m,'all','all']
                for delay in ('0','250','500','1000'):
                    paired=data[scope,p,m,delay,'paired']
                    for clock in ('unlinked','camera','age','paired','reserve'):
                        r=data[scope,p,m,delay,clock]
                        n=r['usable']
                        if (any(r[k]!=int(ref[k]) for k in ('scheduled','recordings','usable')) or
                                sum(r[k] for k in COLUMNS[:4])!=n or abs(r['bias_m'])>r['mae_m']+1.e-6
                                or not r['width_m']>=paired['width_m']>0):
                            raise ValueError('invalid matched results')
                        for s in ('minus','plus'):
                            if (not r[s+'15']<=r[s+'25']<=r[s+'40']<=n or
                                    r['wrong_'+s+'40']>r['wrong_'+s+'25'] or
                                    any(r[s+h]+r['wrong_'+s+h]>n for h in ('25','40'))):
                                raise ValueError('invalid direction counts')
                        if clock=='reserve' and (r['ahead']!=paired['ahead'] or r['behind']>paired['behind']
                                or any(r['plus'+h]!=paired['plus'+h] for h in ('15','25','40'))):
                            raise ValueError('invalid one-sided reserve')
                    if delay=='0':
                        for k in ('mae_m','bias_m'):
                            if abs(paired[k]-float(ref[k]))>5.1e-7:
                                raise ValueError('unmatched nominal error')
                        for k in COLUMNS[4:10]:
                            if abs(paired[k]/n-float(ref[k]))>5.1e-9:
                                raise ValueError('nominal direction mismatch')
                        if scope=='within' and paired['unresolved']!=old['shared_unresolved']:
                            raise ValueError('nominal control mismatch')
    return len(data)


if __name__=='__main__':
    print('Checked',check(),'freshness comparisons')
