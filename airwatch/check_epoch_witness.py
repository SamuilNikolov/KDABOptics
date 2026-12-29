"""Verify the source-time experiment against the public hidden-age controls."""
import csv
from math import isfinite
from .check_weather_grid import ROOT,PROFILES

KEYS=('profile','pattern','quality','rule','population')
MEANS=('mae_m','bias_m','width_m')
PATTERNS=('nominal','step250','step500','step1000','change500','change1000')
TAGS=('fine','coarse','sparse','cut','absent','shared','biased')
RULES=('tagged','reserve','one','two')


def load(path,extra_means=()):
    data={}
    with path.open(newline='') as f:
        for r in csv.DictReader(f,strict=True):
            key=tuple(r.pop(k) for k in KEYS)
            if key in data or None in r or None in r.values():
                raise ValueError('duplicate or malformed group')
            row={}
            for k,v in r.items():
                x=((float(v) if v else None) if k in MEANS+extra_means else int(v))
                if x is not None and (not isfinite(x) or x<0 and k!='bias_m'):
                    raise ValueError('invalid estimate')
                row[k]=x
            data[key]=row
    return data


def validate(r):
    n=r['supported']
    if (r['scheduled']!=14080 or not r['base']>=r['selected']>=n
            or n+r['short']+r['inconsistent']!=r['selected']
            or sum(r[k] for k in ('none','clock_conflict','positive_min'))>r['selected']
            or r['inconsistent']>r['clock_conflict']
            or sum(r[k] for k in ('behind','ahead','inside','unresolved'))!=n):
        raise ValueError('bad trial counts')
    if (any((r[k] is None)!=(n==0) for k in MEANS) or
            n and (abs(r['bias_m'])>r['mae_m']+1e-6 or r['width_m']<=0)):
        raise ValueError('invalid conditional errors')
    for k in ('minus','plus'):
        if (not r[k+'15']<=r[k+'25']<=r[k+'40']<=n or
                r['wrong_'+k+'40']>r['wrong_'+k+'25'] or
                any(r[k+s]+r['wrong_'+k+s]>n for s in ('25','40'))):
            raise ValueError('invalid directions')


def check(root=ROOT):
    data=load(root/'epoch_witness.csv')
    with (root/'freshness_anchor.csv').open(newline='') as f:
        refs={(r['profile'],r['scope'],int(r['extra_ms'])):r for r in csv.DictReader(f)
              if r['method']=='cap4' and r['clock']=='reserve'}
    if len(data)!=1008:
        raise ValueError('wrong grid')
    for p in PROFILES:
        for pat in PATTERNS:
            for tag in TAGS:
                for pop in ('all','both','common'):
                    direct=data[p,pat,tag,'tagged',pop]
                    count=direct['selected']
                    for rule in RULES:
                        r=data[p,pat,tag,rule,pop]
                        validate(r)
                        if (r['base']!=int(refs[p,'within',0]['usable']) or r['selected']!=count
                                or pop=='all' and r['selected']!=r['base']
                                or pop=='both' and r['selected']!=int(refs[p,'across',0]['usable'])
                                or pop=='common' and count!=r['supported']
                                or rule=='reserve' and count!=r['supported']
                                or rule in ('tagged','reserve') and r['inconsistent']
                                or any(r[k]!=direct[k] for k in ('none','clock_conflict','positive_min'))):
                            raise ValueError('different samples')
                        if tag=='absent' and (r['none']!=count or rule!='reserve' and r['supported']):
                            raise ValueError('inferred from absent evidence')
                        if tag in ('fine','coarse','shared','biased') and rule=='reserve' and r!=direct:
                            raise ValueError('changed fully tagged sample')
                        if tag=='absent' and rule=='reserve' and pop!='common' and not pat.startswith('change'):
                            delay=0 if pat=='nominal' else int(pat[4:])
                            old=refs[p,{'all':'within','both':'across'}[pop],delay]
                            if any(r[k]!=(float(old[k]) if k in MEANS else int(old[k])) for k in r.keys()&old.keys()):
                                raise ValueError('prior reserve comparison changed')
    return len(data)


if __name__=='__main__':
    print('Verified',check(),'timestamp comparisons')
