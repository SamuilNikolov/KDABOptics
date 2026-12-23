"""Independently check every prospective full-circuit exposure and policy pairing."""
from collections import defaultdict
from itertools import product

from .check_archive import METRICS,read,rows,verify_files
from .check_pass import PROFILES,identifier

PERIODS = dict(C172P=600,DA42=600,DA62=600,A320neo=960,B739=960)
SETTINGS = [(p,'steady') for p in PROFILES]+list(product(
    ('nominal','slow','combined'),('delayed','interrupted','both')))
COUNTS = ('packets','eligible','active','episodes','clusters')


def audit(data,panels,methods):
    need = {(a,i,p,m,k) for a,i,(p,m),k in product(PERIODS,range(20),SETTINGS,methods)}
    groups = defaultdict(list)
    for r in data:
        key = a,i,p,m,k = r['actor'],int(r['repeat']),r['profile'],r['mode'],r['method']
        if key not in need:
            raise ValueError('unexpected control')
        need.remove(key)
        q = {f:int(r[f]) for f in (*COUNTS,'longest')}
        n = PERIODS[a]*5
        available = n-5 if m in ('steady','delayed') else n*9//10
        if (q['packets']!=n or q['eligible']!=available or not
                0<=q['clusters']<=q['episodes']<=q['active']<=q['eligible']
                or bool(q['clusters'])!=bool(q['active']) or not 0<=q['longest']<=q['active']
                or q['active']>q['episodes']*q['longest']
                or q['episodes'] and q['active']<q['longest']+q['episodes']-1):
            raise ValueError('invalid episode count or exposure')
        for scope in ('all',a):
            groups[scope,p,m,k].append(q)
    if need:
        raise ValueError('missing controls')
    for r in panels:
        key = tuple(r[k] for k in ('scope','profile','mode','method'))
        if key not in groups:
            raise ValueError('unexpected summary')
        g = groups.pop(key)
        q = {k:sum(a[k] for a in g) for k in COUNTS}
        hours = q['packets']/18000.
        if (any(int(r[k])!=v for k,v in q.items()) or int(r['circuits'])!=len(g)
                or int(r['longest'])!=max(a['longest'] for a in g)
                or int(r['affected'])!=sum(bool(a['episodes']) for a in g)
                or float(r['hours'])!=round(hours,6)
                or float(r['eligible_fraction'])!=round(q['eligible']/q['packets'],8)
                or float(r['active_fraction'])!=round(q['active']/q['eligible'],8)
                or any(float(r[k+'_per_hour'])!=round(q[k]/hours,6) for k in ('episodes','clusters'))):
            raise ValueError('wrong control summary')
    if groups:
        raise ValueError('missing summary')
    return len(data)


def verify(root=METRICS):
    folder = root/'exposure_879'
    plan = read(root.parent/'EXPOSURE_879.json')
    prior = read(root.parent/'PASS_878.json')
    manifest = read(folder/'manifest.json')
    verify_files(folder)
    if (manifest['plan']!=identifier(plan) or plan['experiment']!='exposure879' or plan['split']!='prospective'
            or plan['prior']!=identifier(prior) or plan['methods']!=prior['methods'] or plan['repeats']!=20
            or len(set(plan['methods']))!=2 or plan['settings']!=[list(s) for s in SETTINGS]):
        raise ValueError('different control plan')
    n = audit(rows(folder/'circuits.csv'),rows(folder/'summary.csv'),plan['methods'])
    if n!=3400 or n!=manifest['comparisons']:
        raise ValueError('incorrect comparison count')
    return n


if __name__=='__main__':
    print('Verified full circuit comparisons',verify())
