"""Verify historical comparisons against both earlier synthetic camera studies."""
from itertools import product
from math import isfinite

from .check_block_camera import CASES,METRICS,read,rows,verify_files,partitions,check_panels

MODES = ('initial','linked','recent')
PROFILES = ('nominal','quick','switch')
FIELDS = ('stations','old_raw','old_wrong','old_unknown','old_checked','old_early','old_accurate','old_refit',
          'ready','quiet','early','raw','competed','competing','unknown','wrong','retained','provisional',
          'kept_wrong','kept_unknown','checked','signed','prompt','accurate','provisional_accurate',
          'competitor_accurate','restored','gained','lost','refit_gained','refit_lost')


def verify_counts(x,n):
    if (min(x.values())<0 or max(x.values())>n or n!=x['stations']
            or not x['competing']<=x['competed']<=x['raw']<=x['ready']
            or not x['accurate']<=x['prompt']<=x['signed']<=x['checked']<=min(x['retained'],x['quiet'])
            or not x['competitor_accurate']<=min(x['competed'],x['provisional_accurate'])
            or not x['provisional_accurate']<=min(x['accurate'],x['provisional'])
            or not x['provisional']<=x['retained']<=x['raw']
            or x['unknown']+x['wrong']>x['raw'] or x['kept_unknown']>x['unknown']
            or x['kept_wrong']>x['wrong'] or x['kept_unknown']+x['kept_wrong']+x['checked']>x['retained']
            or x['restored']>min(x['checked'],x['old_unknown'])):
        raise ValueError('invalid support or provisional attribution count')
    for prefix,ref in (('','old_accurate'),('refit_','old_refit')):
        a,b,g,l = x['accurate'],x[ref],x[prefix+'gained'],x[prefix+'lost']
        if g-l!=a-b or g>min(a,n-b) or l>min(b,n-a):
            raise ValueError('first response gains do not reconcile')


def reconcile(data,clips,original,refits):
    parts = partitions(clips)
    sizes = {k:12*n for sub in parts for k,n in sub.items()}
    sizes['all'] = 288
    expected = set(product(sizes,PROFILES,CASES,MODES))
    baseline = {(r['scope'],r['profile'],r['case']):r for r in original if r['method']=='robust45'}
    fits = {(r['profile'],r['axis']):int(r['accurate']) for r in refits if r['method']=='linked'}
    index = {}
    for r in data:
        key = sc,p,c,m = r['scope'],r['profile'],r['case'],r['method']
        if key not in expected:
            raise ValueError('unexpected arm')
        expected.remove(key)
        x = {k:int(r[k]) for k in FIELDS}
        index[key] = x
        verify_counts(x,sizes[sc])
        if (any(x['old_'+k]!=int(baseline[sc,p,c][k]) for k in ('raw','wrong','unknown','checked','accurate'))
                or sc=='all' and x['old_refit']!=(fits[p,c] if c in CASES[3:] else 0)
                or c in CASES[:3] and x['signed']):
            raise ValueError('different earlier result')
        for k in ('time','error','age'):
            lo,hi = r[k+'_p50'],r[k+'_p95']
            if (int(r[k+'_n'])!=x['signed'] or not x['signed'] and (lo or hi)
                    or x['signed'] and (not 0<=float(lo)<=float(hi) or not isfinite(float(hi))
                                    or m=='recent' and k=='age' and float(hi)>2.)):
                raise ValueError('invalid conditional quantile')
    if expected:
        raise ValueError('missing case')
    check_panels(index,parts,FIELDS)
    for (sc,p,c,m),x in index.items():
        ctrl = index[sc,p,'noisy',m]
        if ctrl['quiet']!=x['quiet'] or ctrl['early']!=x['early'] or ctrl['raw']+ctrl['quiet']>ctrl['ready']:
            raise ValueError('control outcomes changed')
        initial,linked,recent = [index[sc,p,c,k] for k in MODES]
        for k in ('raw','competed','wrong','unknown','ready'):
            if x[k]!=initial[k]:
                raise ValueError('refit altered alert')
        for k in ('retained','provisional','kept_wrong','kept_unknown','checked'):
            if not recent[k]<=linked[k]<=initial[k]:
                raise ValueError('unsupported increase')
        if recent['accurate']>linked['accurate']:
            raise ValueError('unexpected effect of recency filter')
    return sum(x['stations'] for k,x in index.items() if k[0]=='all')


def audit(folder):
    for base in (folder,METRICS/'block_891',METRICS/'refit_896'):
        verify_files(base)
    meta = read(folder/'manifest.json')
    plan = meta['plan']
    if (meta['jobs']!=864 or plan['experiment']!='historical900' or plan['split']!='development'
            or meta['reference']!=read(METRICS/'refit_896/manifest.json')['rows']
            or plan['references']!=read(METRICS/'block_891/manifest.json')['rows']):
        raise ValueError('changed study attribution')
    return reconcile(rows(folder/'summary.csv'),plan['clips'],rows(METRICS/'block_891/summary.csv'),
                     rows(METRICS/'refit_896/summary.csv'))


if __name__=='__main__':
    print('Verified',audit(METRICS/'historical_900'))
