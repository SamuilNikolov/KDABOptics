"""Verify image attribution, matching and timing against RecordedClock846."""
from hashlib import sha256
from itertools import product
import json
import math

from .check_archive import METRICS,read,rows,verify_files
from .check_delivery import archive,check_panels,partitions
from .check_recorded_clock import CASES as BASE,verify as verify_clock

CASES = (*BASE,'up25','up_delay','up_drift','up_side')
CONTROL = dict(up10='noisy',up25='noisy',up_delay='delay',up_drift='drift2',up_side='side25')
ARMS = ('constant','horizontal','linear','lateral','selected')
COUNTS = ('windows','clips','verified','valid','wrong','unknown','unavailable','inconsistent','unbounded',
          'raw','confirmed','signed','quiet','paired','common','covered','within_2m','within_5m',
          'paired_within_2m',*ARMS[:-1])


def counts(r,n):
    a = {k:int(r[k]) for k in COUNTS}
    v,c,k = a['valid'],r['case'],r['arm']
    e = 0 if c=='radial150' else v
    if (n!=a['windows'] or not all(0<=x<=n for x in a.values())
            or a['verified']+a['unknown']+a['wrong']+a['unavailable']!=n
            or v+a['inconsistent']+a['unbounded']!=a['verified'] or sum(a[m] for m in ARMS[:-1])!=v
            or k=='selected' and a['linear'] or k!='selected' and a[k]!=v
            or not 0<=a['raw']-a['confirmed']<=a['unknown']+a['wrong']
            or not a['paired_within_2m']<=a['paired']<=a['signed']<=a['confirmed']<=v
            or not max(a['paired'],v+a['quiet']-n)<=a['common']<=min(v,a['quiet'])
            or a['paired']<a['common']+a['signed']-v
            or not a['paired_within_2m']<=a['within_2m']<=a['within_5m']<=e or a['covered']>e
            or c not in CONTROL and (a['signed'] or a['quiet'])
            or c not in CONTROL and c!='radial150' and a['covered']+a['confirmed']!=v):
        raise ValueError('inconsistent recorded height counts')
    for name,size in [('error_m',e),('width_m',v),('signed_error_m',e),('hit_error_m',a['paired'])]:
        x,y = r[name+'_p50'],r[name+'_p95']
        if (int(r[name+'_n'])!=size or not size and (x or y) or size and
                (not -math.inf<float(x)<=float(y)<math.inf or name!='signed_error_m' and float(x)<0)):
            raise ValueError('invalid measurement denominators')
    return a


def reconcile(data,ref,clips):
    parts = partitions(clips)
    sizes = {s:n for group in parts for s,n in group.items()}
    sizes['all'] = len(clips)
    clock = {(r['scope'],r['case'],float(r['duration'])):r for r in ref if float(r['bound'])==.25}
    keys = set(product(sizes,CASES,[4.,6.],ARMS))
    index = {}
    for r in data:
        key = s,c,d,k = (r['scope'],r['case'],float(r['duration']),r['arm'])
        if key not in keys or int(r['clips'])!=sizes[s]:
            raise ValueError('wrong exposure grid')
        keys.remove(key)
        index[key] = counts(r,12*sizes[s])
    if keys:
        raise ValueError('missing exposure')
    check_panels(index,parts,COUNTS)
    total = 0
    for (s,c,d,k),a in index.items():
        ref = index[s,c,d,'constant']
        if any(a[f]!=ref[f] for f in ('unavailable','unknown','wrong','verified')):
            raise ValueError('model affects attribution')
        if c in BASE:
            b = clock[s,c,d]
            if (any(a[f]!=int(b[f]) for f in ('unavailable','unknown','wrong'))
                    or ref['inconsistent']!=int(b['rejected'])):
                raise ValueError('clock support mismatch')
        if c in CONTROL:
            b = index[s,CONTROL[c],d,k]
            if a['quiet']!=b['valid']-b['confirmed']:
                raise ValueError('different comparison support')
        if s=='all':
            total += a['windows']
    return total


def verify(root=METRICS):
    verify_clock(root)
    meta,ref = archive(root,'recorded_clock_846')
    folder = root/'recorded_height_852'
    verify_files(folder)
    manifest,data = read(folder/'manifest.json'),rows(folder/'summary.csv')
    p = manifest['plan']
    expected = sha256(json.dumps(meta['plan'],sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    if (p['experiment']!='recorded_height852' or p['split']!='development' or p['source']!=expected
            or any(p[k]!=meta['plan'][k] for k in ('repeats','index','durations','clips'))
            or p['bound']!=.25 or p['sigma']!=3. or tuple(p['cases'])!=CASES or tuple(p['arms'])!=ARMS):
        raise ValueError('incompatible image study')
    n = reconcile(data,ref,p['clips'])
    if n!=40320 or n!=manifest['windows']:
        raise ValueError('incomplete image study')
    return n


if __name__=='__main__':
    print('Verified image height comparisons',verify())
