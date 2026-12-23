"""Audit development coverage, matched gains and conditional timing counts using Python alone."""
from collections import Counter
from itertools import product
from math import isfinite

from .check_archive import METRICS,read,rows,verify_files
from .check_block import TYPES,MODES,CASES,N,PROFILES,inventory,compare
from .check_delivery import check_panels

METHODS = ('angle60','robust45','robust5','best14','plausible14','cautious14','plausible30',
           'dual30','strict30','dual5','strict5')
CONTROLS = (*MODES,'sudden6','tail6','soft6')
SETTINGS = (*PROFILES,'middle6','tail6','switch','sudden6')
KEYS = (('lateral',25),('vertical',25),('oblique',25),('radial',150),('control',0))
DETAIL = ('nominal','quick','combined')
COUNTS = ('stations','raw','quiet','signed','prompt','accurate','block','block_signed','block_accurate',
          'located','exact','timing_possible','timing_only',
          *(k+'_'+tag for k,tag in product(('raw','signed','accurate'),('gained','lost'))))


def exposure(data):
    fields = ('circuits','affected','packets','paired','eligible','peaks','only','active','starts','extra','clusters')
    expected = set(product(('all',*TYPES),CONTROLS,METHODS))
    index = {}
    for r in data:
        key = a,p,m = r['scope'],r['profile'],r['method']
        if key not in expected:
            raise ValueError('invalid condition or duplicate')
        expected.remove(key)
        x = {f:int(r[f]) for f in fields}
        if (min(x.values())<0 or x['affected']>x['circuits']
                or not x['affected']<=x['clusters']<=x['starts']<=x['active']<=x['paired']<=x['packets']
                or not x['extra']<=x['only']<=x['peaks']<=x['eligible']<=x['paired']
                or bool(x['affected'])!=bool(x['starts']) or m=='angle60' and x['peaks']):
            raise ValueError('inconsistent branch counts')
        if a!='all':
            n = 4800 if a in ('A320neo','B739') else 3000
            q,e = (n*9//10,n*4//5) if p=='both' else (n-5,n-15)
            if (x['circuits'],x['packets'],x['paired'],x['eligible'])!=(30,30*n,30*q,30*e):
                raise ValueError('changed circuit exposure')
        hours = x['packets']/18000
        rates = dict(hours=hours,starts_per_hour=x['starts']/hours,clusters_per_hour=x['clusters']/hours,
                     active_fraction=x['active']/x['paired'])
        if any(not abs(float(r[k])-v)<1.e-7 for k,v in rates.items()):
            raise ValueError('wrong exposure rate')
        index[key] = x
    if expected:
        raise ValueError('incomplete exposure')
    check_panels(index,[TYPES],fields)
    for (a,p,m),x in index.items():
        baseline = index[a,p,'angle60']
        if (x['active']!=baseline['active']+x['only']
                or not x['extra']<=x['starts']<=baseline['starts']+x['extra']):
            raise ValueError('impossible addition')
    return sum(index['all',p,'angle60']['packets'] for p in CONTROLS)


def timing(a):
    if (min(a.values())<0 or max(a.values())>a['stations']
            or a['block_accurate']+a['timing_only']!=a['timing_possible']
            or a['timing_possible']>min(a['block_signed'],a['prompt'])):
        raise ValueError('invalid paired timing subsets')


def shifts(main,groups,sizes):
    keys = {(f,p,h,m,*case) for f,p,h,m,case in product(N,SETTINGS,(0,200),METHODS,CASES)}
    index = {}
    for r in main:
        key = (r['family'],r['profile'],int(r['delay_ms']),r['method'],r['axis'],int(r['size']))
        if key not in keys:
            raise ValueError('duplicate or unexpected condition')
        keys.remove(key)
        index[key] = r
    if keys:
        raise ValueError('missing shifts')
    for (f,p,h,m,axis,size),r in index.items():
        ref = index[f,p,h,'angle60',axis,size]
        ctrl = index[f,p,h,m,'control',0]
        compare(r,ref,N[f])
        timing({k:int(r[k]) for k in COUNTS})
        if (r['quiet']!=ctrl['quiet'] or int(ctrl['raw'])+int(ctrl['quiet'])>N[f]
                or int(r['quiet'])>int(ref['quiet'])):
            raise ValueError('inconsistent paired control')
        for k in ('required','width','nearest','lower_right','lower_up'):
            for q in ('p50','p95'):
                v = r[k+'_'+q]
                if not int(r['block_signed']):
                    if v:
                        raise ValueError('unsupported timing estimate')
                    continue
                x = float(v)
                if (not isfinite(x) or x<0. or x>float(r[k+'_p95'])
                        or k=='required' and x>float(r['block_error_'+q])+1.e-5
                        or k in ('lower_right','lower_up') and x>float(r['nearest_'+q])+1.e-5):
                    raise ValueError('impossible timing limit')
    expected = {(f,label,p,m,*c) for (f,label),p,m,c in product(sizes,DETAIL,METHODS,KEYS)}
    totals = {}
    for r in groups:
        key = f,label,p,m,d,x = r['family'],r['scope'],r['profile'],r['method'],r['axis'],int(r['size'])
        if key not in expected or int(r['stations'])!=sizes[f,label] or int(r['delay_ms'])!=0:
            raise ValueError('incorrect group membership')
        expected.remove(key)
        a = {k:int(r[k]) for k in COUNTS}
        timing(a)
        totals.setdefault(((f,p,0,m,d,x),label.split('_')[0]),Counter()).update(a)
    if expected:
        raise ValueError('missing subgroup')
    for (key,_),a in totals.items():
        if any(a[k]!=int(index[key][k]) for k in COUNTS):
            raise ValueError('group totals do not reconcile')
    return sum(int(r['stations']) for r in main)


def audit(mode,folder):
    verify_files(folder)
    meta = read(folder/'manifest.json')
    plan = meta['plan']
    exp,n = dict(controls=('adaptive892',2250),shifts=('adaptive893',680))[mode]
    if (plan['split']!='development' or plan['experiment']!=exp or meta['jobs']!=n
            or tuple(plan['methods'])!=METHODS):
        raise ValueError('invalid experiment')
    data = rows(folder/'summary.csv')
    if mode=='controls':
        return exposure(data)
    return shifts(data,rows(folder/'subgroups.csv'),inventory(rows(folder/'stations.csv')))


if __name__=='__main__':
    for mode,folder in [('controls','adaptive_892'),('shifts','adaptive_893')]:
        print(mode,audit(mode,METRICS/folder))
