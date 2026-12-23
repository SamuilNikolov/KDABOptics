"""Offline reconciliation of timing results and matched 30 s reference trials."""
from hashlib import sha256
from itertools import product
import json
import math

from .check_archive import METRICS,read,rows,verify_files
from .check_clock import verify as check_baseline

MATCH = dict(clock='quiet',large_clock='quiet',mixed='north25',
             drift_clock='drift2',east_clock='east_drift')
FIELDS = ('windows','valid','excluded','covered','full','signed','reversed','false_sign',
          'quiet','paired','released_only','constant_only','opposite')
CASES = ('quiet','clock','large_clock','north25','mixed','along10','radial150',
         'drift2','drift_clock','east_drift','east_clock','side25')
METHODS = ('constant','world','camera','combined','envelope')


def counts(r,n):
    a = {k:int(r[k]) for k in FIELDS}
    c = r['case']
    v,e = a['valid'],a['excluded']
    if (a['windows']!=n or min(a.values())<0 or max(a.values())>n or e>v
            or a['signed']+a['reversed']+a['false_sign']!=e
            or a['full']>v-e or a['covered']>v or a['released_only']+a['opposite']>e
            or c=='large_clock' and a['covered']
            or c!='large_clock' and a['full']>a['covered']
            or not max(0,a['signed']+a['quiet']-n)<=a['paired']<=min(a['signed'],a['quiet'])
            or c in MATCH and a['false_sign']
            or c not in MATCH and (a['false_sign']!=e or v-e!=a['covered'] or a['quiet'])):
        raise ValueError('inconsistent timing outcomes')
    for f,k in [('width_ms',v),('best_error_ms',0 if r['method']=='envelope' else v)]:
        lo,hi = r[f+'_p50'],r[f+'_p95']
        if (int(r[f+'_n'])!=k or not k and (lo or hi)
                or k and not 0<=float(lo)<=float(hi)<math.inf
                or k and f=='width_ms' and float(hi)>500.):
            raise ValueError('invalid interval summary')
    return a


def verify(root=METRICS):
    check_baseline(root)
    folder = root/'motion_clock_867'
    verify_files(folder)
    m = read(folder/'manifest.json')
    plan = m['plan']
    base = read(root/'clock_845'/'manifest.json')['plan']
    ref = sha256(json.dumps(base,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if (plan['experiment']!='motion_clock867' or plan['split']!='development'
            or plan['prior']!=ref or tuple(plan['cases'])!=CASES or tuple(plan['methods'])!=METHODS
            or plan['controls']!=MATCH or plan['bound_s']!=.25 or plan['durations']!=[30,60,90]
            or plan['sigmas']!=[.5,3.]):
        raise ValueError('different timing comparison')
    old = {(r['case'],float(r['sigma'])):r for r in rows(root/'clock_845'/'summary.csv')
           if r['scope']=='all' and int(r['duration'])==30 and float(r['bound'])==.25}
    sizes = {s:320//len(g) for g in (base['actors'],base['phases']) for s in g}
    expected = set(product(['all'],CASES,(.5,3.),(30,60,90),METHODS))
    expected.update(product(sizes,CASES,[3.],[90],('constant','envelope')))
    index = {}
    n = 0
    for r in rows(folder/'summary.csv'):
        key = g,c,s,d,k = r['scope'],r['case'],float(r['sigma']),int(r['duration']),r['method']
        if key not in expected:
            raise ValueError('unknown timing cell')
        expected.remove(key)
        a = counts(r,sizes.get(g,320))
        if g=='all':
            n += a['windows']
            if (c,s) in old and k=='constant' and d==30:
                b = old[c,s]
                if (a['valid']!=320-int(b['inconsistent']) or a['full']!=int(b['full_domain'])
                        or a['covered']!=int(b['covers']) or a['signed']!=int(b['correct_sign'])
                        or a['excluded']!=int(b['excludes_zero'])):
                    raise ValueError('clock reference discrepancy')
        index[key] = a
    if expected or n!=m['comparisons'] or n!=115200:
        raise ValueError('incomplete timing study')
    for (g,c,s,d,k),a in index.items():
        b = index[g,c,s,d,'constant']
        if (a['excluded']-b['excluded']!=a['released_only']-a['constant_only']
                or k=='envelope' and (a['opposite'] or a['valid']<b['valid']
                                      or a['covered']<b['covered'] or a['full']<b['full'])):
            raise ValueError('inconsistent constant comparison')
        if c in MATCH:
            ref = index[g,MATCH[c],s,d,k]
            if a['quiet']!=ref['valid']-ref['excluded']:
                raise ValueError('incorrect timing control')
        if g=='all' and d==90 and s==3. and k in ('constant','envelope'):
            for group in (base['actors'],base['phases']):
                if any(a[f]!=sum(index[x,c,s,d,k][f] for x in group) for f in FIELDS):
                    raise ValueError('inconsistent subgroup')
    return n


if __name__=='__main__':
    print('Verified timing comparisons',verify())
