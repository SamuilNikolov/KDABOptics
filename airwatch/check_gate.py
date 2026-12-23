"""Verify nested controls and paired station outcomes for Gate901 and Gate902."""
from collections import Counter,defaultdict
from itertools import product
from math import isfinite

from .check_archive import METRICS,read,rows,verify_files
from .check_block import TYPES,N,inventory
from .check_delivery import check_panels

from .check_transition import counts,EVENTS,BR,PAIRED

BRANCHES = ('strict5','cautious14')
BASELINES = ('angle60',*BRANCHES)
RULES = ('refit',*(f'step{n}' for n in (12,15,18,21)),
         *(prefix+n for prefix in ('raw','timed') for n in ('12','15','18','21','12x12','15x12','15x15')))
METHODS = (*BASELINES,*(b+'_'+k for b,k in product(BRANCHES,RULES)))
CASES = (('control',0),*((a,d) for a in ('lateral','vertical') for d in (10,15,25,50,100)),
         ('oblique',25),('sloped',25),('east',25),('north',25),('forward',100),
         ('radial',150),('ramp',1),('ramp',2))
CONTROLS = ('nominal','switch','middle6','tail6','sudden6','both','combined','delay',
            'reset3','reset6','reset_switch','quick','larger','slow','persistent_optics')
SETTINGS = ('nominal','quick','middle6','tail6','slow','switch','combined','reset6','reset_switch')
DETAIL = ('nominal','quick','switch','reset_switch')
KEYS = (('lateral',25),('vertical',25),('oblique',25),('sloped',25),('control',0),('radial',150))
def exposure(data,methods=METHODS,repeats=40):
    fields = ('circuits','affected','packets','paired','active','starts','jumps','levels','blocks','clusters')
    expected = set(product(('all',*TYPES),CONTROLS,methods))
    index = {}
    for r in data:
        key = actor,p,m = r['scope'],r['profile'],r['method']
        if key not in expected:
            raise ValueError('duplicate or unknown control')
        expected.remove(key)
        x = {k:int(r[k]) for k in fields}
        if (min(x.values())<0 or x['affected']>x['circuits'] or bool(x['affected'])!=bool(x['active'])
                or not x['affected']<=x['clusters']<=x['starts']<=x['active']<=x['paired']<=x['packets']
                or x['starts']!=x['jumps']+x['levels']+x['blocks'] or m=='angle60' and x['blocks']):
            raise ValueError('inconsistent episode partition')
        if actor!='all':
            n = 4800 if actor in ('A320neo','B739') else 3000
            q = n*9//10 if p=='both' else n-5
            if (x['circuits'],x['packets'],x['paired'])!=(repeats,repeats*n,repeats*q):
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
        base = index[a,p,m.split('_')[0]]
        if x['active']>base['active'] or base['active']<index[a,p,'angle60']['active']:
            raise ValueError('non-nested control activity')
    return sum(index['all',p,'angle60']['packets'] for p in CONTROLS)


def shifts(data,groups,sizes,methods=METHODS,totals_by_family=None):
    n = N if totals_by_family is None else totals_by_family
    expected = {(f,p,h,m,*c) for f,p,h,m,c in product(n,SETTINGS,(0,200),methods,CASES)}
    index = {}
    for r in data:
        key = f,p,h,m,d,z = r['family'],r['profile'],int(r['delay_ms']),r['method'],r['axis'],int(r['size'])
        if key not in expected:
            raise ValueError('unexpected station row')
        expected.remove(key)
        x = counts(r,n[f])
        index[key] = x
        for k in ('time','error'):
            a,b = r[k+'_p50'],r[k+'_p95']
            if (not x['signed'] and (a or b) or x['signed'] and
                    (not 0<=float(a)<=float(b) or not isfinite(float(b)) or k=='time' and float(b)>=9.)):
                raise ValueError('invalid conditional quantiles')
    if expected:
        raise ValueError('missing station row')
    for (f,p,h,m,d,z),x in index.items():
        branch = m.split('_')[0]
        ctrl = index[f,p,h,m,'control',0]
        same = index[f,p,h,branch,d,z]
        if (x['quiet']!=ctrl['quiet'] or ctrl['raw']+x['quiet']>n[f]
                or x['raw']>same['raw'] or same['quiet']>x['quiet']
                or m=='angle60' and x['block']):
            raise ValueError('inconsistent paired controls')
        for tag,ref in [('base',index[f,p,h,'angle60',d,z]),('same',same)]:
            for k in PAIRED:
                g,l = x[k+'_'+tag+'_gained'],x[k+'_'+tag+'_lost']
                if (g-l!=x[k]-ref[k] or g>min(n[f]-ref[k],x[k]) or l>min(n[f]-x[k],ref[k])
                        or tag=='same' and k=='raw' and g or x is ref and (g or l)):
                    raise ValueError('inconsistent paired differences')
    expected = {(f,label,p,m,*c) for (f,label),p,m,c in product(sizes,DETAIL,methods,KEYS)}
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
    exp,n = dict(controls=('gate901',3000),shifts=('gate902',680))[mode]
    if (plan['split']!='development' or plan['experiment']!=exp or meta['jobs']!=n
            or tuple(plan['methods'])!=METHODS):
        raise ValueError('invalid study')
    data = rows(folder/'summary.csv')
    if mode=='controls':
        return exposure(data)
    return shifts(data,rows(folder/'subgroups.csv'),inventory(rows(folder/'stations.csv')))


if __name__=='__main__':
    for mode,folder in [('controls','gate_901'),('shifts','gate_902')]:
        print(mode,audit(mode,METRICS/folder))
