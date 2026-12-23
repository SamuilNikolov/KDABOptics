"""Reconcile the vertical comparison with its clock-study stations and denominators."""
from hashlib import sha256
from itertools import product
import json
import math

from .check_archive import METRICS,read,rows,verify_files
from .check_clock import CASES as ORIGINAL,verify as verify_clock

ARMS = ('constant','horizontal','linear','lateral','selected')
CASES = ORIGINAL+('east_drift','north_drift','up_east_drift','up_lateral_drift','up_clock')
CONTROL = dict(up10='quiet',up_clock='clock',up_east_drift='east_drift',up_lateral_drift='drift2')
COUNTS = ('windows','valid','full','unbounded','inconsistent','alerts','correct_sign','quiet','paired',
          'paired_without_vector','covered','within_2m','within_5m','paired_within_2m',*ARMS[:-1])


def counts(r):
    a = {k:int(r[k]) for k in COUNTS}
    n,v,c,k = a['windows'],a['valid'],r['case'],r['arm']
    e = 0 if c=='radial150' else v
    if (n!=(320 if r['scope']=='all' else 40) or not all(0<=x<=n for x in a.values())
            or v+a['unbounded']+a['inconsistent']!=n or sum(a[m] for m in ARMS[:-1])!=n
            or k=='selected' and a['linear'] or k!='selected' and a[k]!=n
            or not a['paired_within_2m']<=a['paired']<=a['correct_sign']<=a['alerts']<=v
            or a['paired']>a['quiet'] or a['paired_without_vector']>a['paired']
            or not a['paired_within_2m']<=a['within_2m']<=a['within_5m']<=e or a['covered']>e
            or c not in CONTROL and c!='along10' and a['correct_sign']
            or c not in CONTROL and c not in ('along10','radial150') and a['covered']+a['alerts']!=v
            or c not in ORIGINAL and (a['full'] or a['paired_without_vector'])
            or c in ORIGINAL and not 0<=a['paired']-a['paired_without_vector']<=a['full']):
        raise ValueError('inconsistent vertical counts')
    for name,size in [('error_m',e),('width_m',v),('signed_error_m',e),('hit_error_m',a['paired'])]:
        x,y = r[name+'_p50'],r[name+'_p95']
        if (int(r[name+'_n'])!=size or (not size and (x or y)) or size and
                (not -math.inf<float(x)<=float(y)<math.inf or name!='signed_error_m' and float(x)<0)):
            raise ValueError('invalid height quantiles')
    return a


def reconcile(data,ref,phases):
    full = {(r['scope'],float(r['sigma']),int(r['duration']),r['case']):int(r['conditional'])
            for r in ref if float(r['bound'])==.25}
    expected = set(product(['all',*phases],[.5,3.,6.],[6,14,30],CASES,ARMS))
    index = {}
    for r in data:
        key = r['scope'],float(r['sigma']),int(r['duration']),r['case'],r['arm']
        if key not in expected:
            raise ValueError('wrong height grid')
        expected.remove(key)
        index[key] = counts(r)
    if expected:
        raise ValueError('missing height results')
    total = 0
    for (scope,s,d,c,k),a in index.items():
        if a['full']!=(full[scope,s,d,c] if c in ORIGINAL else 0):
            raise ValueError('changed clock denominator')
        if c in CONTROL:
            b = index[scope,s,d,CONTROL[c],k]
            if (a['quiet']!=b['valid']-b['alerts']
                    or a['paired']<a['correct_sign']+a['quiet']-a['windows']):
                raise ValueError('unpaired vertical changes')
        elif a['quiet']:
            raise ValueError('unexpected comparison')
        if scope=='all':
            total += a['windows']
            if any(a[f]!=sum(index[p,s,d,c,k][f] for p in phases) for f in COUNTS):
                raise ValueError('height phase counts differ')
    return total


def verify(root=METRICS):
    verify_clock(root)
    folder = root/'height_851'
    verify_files(folder)
    ref = root/'clock_845'
    original = read(ref/'manifest.json')['plan']
    expected = sha256(json.dumps(original,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    manifest = read(folder/'manifest.json')
    p = manifest['plan']
    if (p['source']!=expected or p['experiment']!='height851' or p['split']!='development'
            or tuple(p['cases'])!=CASES or tuple(p['arms'])!=ARMS or p['bound']!=.25
            or any(p[k]!=original[k] for k in ('repeats','durations','sigmas'))):
        raise ValueError('different height experiment')
    n = reconcile(rows(folder/'summary.csv'),rows(ref/'summary.csv')+rows(ref/'phase.csv'),original['phases'])
    if n!=216000 or n!=manifest['windows']:
        raise ValueError('wrong height trial count')
    return n


if __name__=='__main__':
    print('Verified height comparisons',verify())
