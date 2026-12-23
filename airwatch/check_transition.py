"""Verify nested controls and paired station outcomes for Scale897 and Scale898."""
from collections import Counter,defaultdict
from itertools import product
from math import isfinite

from .check_archive import METRICS,read,rows,verify_files
from .check_block import TYPES,N,CASES,inventory
from .check_delivery import check_panels

LIMITS = ('original','fixed12','fixed15','guard8','guard10','guard12')
BRANCHES = ('none','strict5','cautious14')
METHODS = tuple(k+'_'+b for k,b in product(LIMITS,BRANCHES))
CONTROLS = ('nominal','switch','middle6','tail6','sudden6','both','combined','delay',
            'reset3','reset6','reset_switch')
SETTINGS = ('nominal','quick','middle6','tail6','slow','switch','combined','reset6','reset_switch')
DETAIL = ('nominal','quick','switch','reset_switch')
KEYS = (('lateral',25),('vertical',25),('oblique',25),('sloped',25),('control',0),('radial',150))
BR = ('jump','level','block')
PAIRED = ('raw','signed','accurate')
EVENTS = ('stations','quiet','raw','signed','prompt','accurate',*BR,
          *(k+'_accurate' for k in BR),
          *(k+'_'+ref+'_'+action for k,ref,action in product(PAIRED,('base','same'),('gained','lost'))))


def exposure(data):
    fields = ('circuits','affected','packets','paired','active','starts','jumps','levels','blocks','clusters')
    expected = set(product(('all',*TYPES),CONTROLS,METHODS))
    index = {}
    for r in data:
        key = actor,p,m = r['scope'],r['profile'],r['method']
        if key not in expected:
            raise ValueError('duplicate or unknown control')
        expected.remove(key)
        x = {k:int(r[k]) for k in fields}
        if (min(x.values())<0 or x['affected']>x['circuits'] or bool(x['affected'])!=bool(x['active'])
                or not x['affected']<=x['clusters']<=x['starts']<=x['active']<=x['paired']<=x['packets']
                or x['starts']!=x['jumps']+x['levels']+x['blocks'] or m.endswith('_none') and x['blocks']):
            raise ValueError('inconsistent episode partition')
        if actor!='all':
            n = 4800 if actor in ('A320neo','B739') else 3000
            q = n*9//10 if p=='both' else n-5
            if (x['circuits'],x['packets'],x['paired'])!=(36,36*n,36*q):
                raise ValueError('different scheduled exposure')
        hours = x['packets']/18000.
        rates = dict(hours=hours,starts_per_hour=x['starts']/hours,clusters_per_hour=x['clusters']/hours,
                     active_fraction=x['active']/x['paired'])
        if any(not abs(float(r[k])-v)<1.e-7 for k,v in rates.items()):
            raise ValueError('invalid control rate')
        index[key] = x
    if expected:
        raise ValueError('incomplete controls')
    check_panels(index,[TYPES],fields)
    for (a,p,m),x in index.items():
        guard,branch = m.split('_')
        if not index[a,p,guard+'_none']['active']<=x['active']<=index[a,p,'original_'+branch]['active']:
            raise ValueError('non-nested control activity')
    return sum(index['all',p,'original_none']['packets'] for p in CONTROLS)


def counts(r,n):
    x = {k:int(r[k]) for k in EVENTS}
    if (x['stations']!=n or min(x.values())<0 or max(x.values())>n
            or not x['accurate']<=x['prompt']<=x['signed']<=min(x['raw'],x['quiet'])
            or sum(x[k] for k in BR)!=x['raw'] or sum(x[k+'_accurate'] for k in BR)!=x['accurate']
            or any(x[k+'_accurate']>x[k] for k in BR) or r['method'].endswith('_none') and x['block']
            or r['axis'] in ('control','radial') and x['signed']):
        raise ValueError('inconsistent first-response counts')
    return x


def shifts(data,groups,sizes):
    expected = {(f,p,h,m,*c) for f,p,h,m,c in product(N,SETTINGS,(0,200),METHODS,CASES)}
    index = {}
    for r in data:
        key = f,p,h,m,d,z = r['family'],r['profile'],int(r['delay_ms']),r['method'],r['axis'],int(r['size'])
        if key not in expected:
            raise ValueError('unexpected station row')
        expected.remove(key)
        x = counts(r,N[f])
        index[key] = x
        for k in ('time','error'):
            a,b = r[k+'_p50'],r[k+'_p95']
            if (not x['signed'] and (a or b) or x['signed'] and
                    (not 0<=float(a)<=float(b) or not isfinite(float(b)) or k=='time' and float(b)>=9.)):
                raise ValueError('invalid conditional quantiles')
    if expected:
        raise ValueError('missing station row')
    for (f,p,h,m,d,z),x in index.items():
        guard,branch = m.split('_')
        ctrl = index[f,p,h,m,'control',0]
        standalone = index[f,p,h,guard+'_none',d,z]
        same = index[f,p,h,'original_'+branch,d,z]
        if (x['quiet']!=ctrl['quiet'] or ctrl['raw']+x['quiet']>N[f]
                or not standalone['raw']<=x['raw']<=same['raw']
                or not same['quiet']<=x['quiet']<=standalone['quiet']):
            raise ValueError('inconsistent paired controls')
        for tag,ref in [('base',index[f,p,h,'original_none',d,z]),('same',same)]:
            for k in PAIRED:
                g,l = x[k+'_'+tag+'_gained'],x[k+'_'+tag+'_lost']
                if (g-l!=x[k]-ref[k] or g>min(N[f]-ref[k],x[k]) or l>min(N[f]-x[k],ref[k])
                        or tag=='same' and k=='raw' and g or x is ref and (g or l)):
                    raise ValueError('inconsistent paired differences')
    expected = {(f,label,p,m,*c) for (f,label),p,m,c in product(sizes,DETAIL,METHODS,KEYS)}
    totals = defaultdict(Counter)
    for r in groups:
        key = f,label,p,m,d,z = r['family'],r['scope'],r['profile'],r['method'],r['axis'],int(r['size'])
        if key not in expected or int(r['delay_ms']):
            raise ValueError('unexpected subgroup')
        expected.remove(key)
        totals[(f,p,0,m,d,z),label.split('_')[0]].update(counts(r,sizes[f,label]))
    if expected or any(x!=index[key] for (key,_),x in totals.items()):
        raise ValueError('subgroups fail to reconcile')
    return sum(x['stations'] for x in index.values())


def audit(mode,folder):
    verify_files(folder)
    meta = read(folder/'manifest.json')
    plan = meta['plan']
    exp,n = dict(controls=('scale897',1980),shifts=('scale898',680))[mode]
    if (plan['split']!='development' or plan['experiment']!=exp or meta['jobs']!=n
            or tuple(plan['methods'])!=METHODS):
        raise ValueError('invalid study')
    data = rows(folder/'summary.csv')
    if mode=='controls':
        return exposure(data)
    return shifts(data,rows(folder/'subgroups.csv'),inventory(rows(folder/'stations.csv')))


if __name__=='__main__':
    for mode,folder in [('controls','scale_897'),('shifts','scale_898')]:
        print(mode,audit(mode,METRICS/folder))
