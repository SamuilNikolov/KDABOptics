"""Reconcile weather, aircraft and acquisition subtotals with the paired crossovers."""
import csv
from itertools import combinations
from math import isclose,isfinite
from pathlib import Path
from statistics import mean

ROOT=Path(__file__).resolve().parents[1]/'docs'/'metrics'
SKIES=('high-noon','cold-front','backlight','three-decks','sunset')
PROFILES=('bundled','guarded')
PASSAGE={'raised':'arrival','elevated':'departure'}
CONFIGS=('arrival','climb','crossing','departure','elevated','jet739','raised','roll42',
         'trainer','twin42','twin62')
COUNTS=('scheduled','positions','unsupported','missing','outside20','issued','correct',
        'diamond_swaps','draws','usable','false_direction','minus40','plus40')
PAIRS=('positions','correct','plus40','minus40')
CATEGORIES=('both','lost','gained','neither')
ERRORS=('along_mae_m','vertical_mae_m','speed_mae_mps')
SHARED=tuple(s+'_mae_'+v for s in ('before','after') for v in ('along_m','vertical_m','speed_mps'))


def read(path,keys):
    data={}
    with path.open(newline='') as f:
        for row in csv.DictReader(f,strict=True):
            key=tuple(row.pop(k) for k in keys)
            if key in data or None in row or None in row.values():
                raise ValueError('duplicate group or malformed row')
            parsed={}
            for k,v in row.items():
                if k in ERRORS+SHARED or k.endswith('_pct'):
                    parsed[k]=float(v) if v else None
                else:
                    parsed[k]=int(v)
                if parsed[k] is not None and (not isfinite(parsed[k]) or parsed[k]<0.):
                    raise ValueError('invalid measurement')
            data[key]=parsed
    return data


def check_mean(r,members,weight,keys):
    for key in keys:
        if not r[weight]:
            if r[key] is not None:
                raise ValueError('mean without observations')
            continue
        if r[key] is None or any(x[key] is None for x in members if x[weight]):
            raise ValueError('missing mean on supported observations')
        expected=sum(x[weight]*x[key] for x in members if x[weight])/r[weight]
        if not isclose(r[key],expected,abs_tol=.000011):
            raise ValueError('inconsistent weighted mean')


def check_pair(r,a,b):
    if (r['scheduled']!=a['scheduled'] or r['scheduled']!=b['scheduled'] or
            r['draws']!=a['draws'] or r['draws']!=b['draws']):
        raise ValueError('unequal pair denominators')
    for key in PAIRS:
        both,lost,gained,neither=[r[key+'_'+tag] for tag in CATEGORIES]
        n=r['draws'] if key in ('plus40','minus40') else r['scheduled']
        if (both+lost!=a[key] or both+gained!=b[key] or both+lost+gained+neither!=n):
            raise ValueError('transition does not match marginal totals')
    if r['correct_both']>r['positions_both']:
        raise ValueError('impossible shared labels')
    check_mean(r,[r],'positions_both',SHARED)


def check(root=ROOT):
    with (root/'weather_layout.csv').open(newline='') as f:
        plan={(r['trajectory'],r['weather']):(r['aircraft'],'original' if r['recorded']=='1' else 'new')
              for r in csv.DictReader(f,strict=True)}
    scores=read(root/'weather_grid_scores.csv',['profile','weather','grouping','value'])
    pairs=read(root/'weather_grid_contrasts.csv',['profile','before','after','config'])
    if len(plan)!=55 or len(scores)!=140 or len(pairs)!=240:
        raise ValueError('incomplete output')
    for arm in PROFILES:
        for sky in SKIES:
            groups={('all','all'):CONFIGS}
            groups.update({('config',c):[c] for c in CONFIGS})
            for cohort in ('original','new'):
                groups['cohort',cohort]=[c for c in CONFIGS if plan[c,sky][1]==cohort]
            for (tag,key),names in groups.items():
                r=scores[arm,sky,tag,key]
                by_type={}
                for c in names:
                    by_type.setdefault(plan[c,sky][0],[]).append(scores[arm,sky,'config',c])
                members=[scores[arm,sky,'config',c] for c in names]
                if not (r['configurations']==len(names)
                        and r['passages']==len({PASSAGE.get(c,c) for c in names})
                        and r['types']==len(by_type)
                        and r['scheduled']==12*len(names)==r['positions']+r['unsupported']+r['missing']
                        and r['outside20']<=r['positions']
                        and r['correct']+r['diamond_swaps']<=r['issued']<=r['positions']
                        and r['draws']==256*len(names)>=r['usable']
                        and r['usable']>=max(r['plus40'],r['minus40'],r['false_direction'])
                        and all(r[k]==sum(x[k] for x in members) for k in COUNTS)):
                    raise ValueError('inconsistent grouping '+str((arm,sky,tag,key)))
                check_mean(r,members,'positions',ERRORS)
                for col,n,rate in [('positions',12,'position'),('correct',12,'correct'),('plus40',256,'plus40')]:
                    expected=100.*mean(mean(x[col] for x in group)/n for group in by_type.values())
                    if not isclose(expected,r['balanced_'+rate+'_pct'],abs_tol=.000051):
                        raise ValueError('wrong type weighting')
        for a,b in combinations(SKIES,2):
            for c in ('all',*CONFIGS):
                tag='all' if c=='all' else 'config'
                r=pairs[arm,a,b,c]
                check_pair(r,scores[arm,a,tag,c],scores[arm,b,tag,c])
                names=CONFIGS if c=='all' else [c]
                if r['cohort_changes']!=sum(plan[n,a][1]!=plan[n,b][1] for n in names):
                    raise ValueError('incorrect cohort count')
                members=[pairs[arm,a,b,n] for n in names]
                for k in PAIRS:
                    for t in CATEGORIES:
                        key=k+'_'+t
                        if r[key]!=sum(x[key] for x in members):
                            raise ValueError('wrong contrast subtotal')
                check_mean(r,members,'positions_both',SHARED)
    return len(scores)+len(pairs)


if __name__=='__main__':
    print('Verified',check(),'weather groups')
