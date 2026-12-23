"""Audit sign-reversal and scale comparisons against frozen velocity results."""
from hashlib import sha256
from itertools import product
import json
import math

from .check_archive import METRICS
from .check_delivery import archive,check_panels,partitions
from .check_joint import POSITIONS,verify as verify_joint

SCALES = ('reported','ray','span','midpoint','segment','free')
DIRECTIONS = tuple((p,o) for p in POSITIONS for o in
                   (('base',) if p in ('delay','noisy') else ('same','opposite')))
CASES = ('nominal','side2','side5','climb2','speed10')
EXPOSURE = ('verified','votes','settled_votes','no_votes')
COMMON = ('windows','clips',*EXPOSURE,'early','alerts','confirmed','quiet_usable','paired',
          'median_error_mps_n','settled_s_n')
COUNTS = (*COMMON,'paired_2s',*(p+'_'+s for p in ('report','same') for s in ('common','both','gained','lost')))


def check_pair(a,b,prefix):
    common,both,gain,loss = [a[prefix+'_'+k] for k in ('common','both','gained','lost')]
    x,y,n = a['quiet_usable'],b['quiet_usable'],a['windows']
    if (not max(0,x+y-n)<=common<=min(x,y) or both+gain+loss>common
            or not both+gain<=a['paired']<=both+gain+x-common
            or not both+loss<=b['paired']<=both+loss+y-common
            or a is b and (common!=x or gain or loss or both!=a['paired'])):
        raise ValueError('inconsistent shared detection counts')


def reconcile(data,source,clips,repeats):
    parts = partitions(clips)
    sizes = {k:n for part in parts for k,n in part.items()}
    sizes['all'] = len(clips)
    refs = {(r['scope'],r['position'],r['case'],r['scale']):r for r in source}
    keys = set(product(sizes,DIRECTIONS,CASES,SCALES))
    index = {}
    for r in data:
        scope,p,o,c,m = (r[k] for k in ('scope','position','orientation','case','scale'))
        key = (scope,(p,o),c,m)
        if key not in keys:
            raise ValueError('unexpected direction comparison')
        keys.remove(key)
        a = {k:int(r[k]) for k in COUNTS}
        n = a['windows']
        if (min(a.values())<0 or a['clips']!=sizes[scope] or n!=repeats*sizes[scope]
                or not 0<=n-a['no_votes']<=a['settled_votes']<=a['votes']<=a['verified']<=45*n
                or not a['paired_2s']<=a['paired']<=a['confirmed']<=a['alerts']<=n
                or not a['paired']<=a['quiet_usable']<=n-a['no_votes'] or a['early']>n
                or a['paired']<a['confirmed']+a['quiet_usable']-n
                or c=='nominal' and (a['paired'] or a['quiet_usable']+max(a['alerts'],a['early'])>n)
                or a['settled_s_n']!=a['paired'] or a['median_error_mps_n']>n
                or m in ('segment','free') and a['median_error_mps_n']
                or m not in ('segment','free') and a['median_error_mps_n']<n-a['no_votes']):
            raise ValueError('inconsistent direction counts')
        for f in ('median_error_mps','settled_s'):
            x,y = r[f+'_p50'],r[f+'_p95']
            if (not a[f+'_n'] and (x or y) or a[f+'_n'] and
                    (not 0<=float(x)<=float(y)<math.inf or f=='settled_s' and float(y)>=9.)):
                raise ValueError('bad measurements')
        if o!='opposite' and m in ('reported','span'):
            original = refs[scope,p,c,m]
            if (any(a[k]!=int(original.get(k) or 0) for k in COMMON)
                    or any(str(r[k] or '')!=str(original.get(k) or '') for k in
                           ('median_error_mps_p50','median_error_mps_p95','settled_s_p50','settled_s_p95'))):
                raise ValueError('baseline velocity results changed')
        index[key] = a
    if keys:
        raise ValueError('missing direction comparisons')
    check_panels(index,parts,COUNTS)
    total = 0
    for (scope,(p,o),c,m),a in index.items():
        source = 'span' if m in ('span','midpoint','segment') else 'reported'
        base = index[scope,(p,o),'nominal',source]
        if (any(a[f]!=base[f] for f in EXPOSURE)
                or a['quiet_usable']!=index[scope,(p,o),'nominal',m]['quiet_usable']):
            raise ValueError('unequal exposure or quiet counts')
        check_pair(a,index[scope,(p,o),c,'reported'],'report')
        check_pair(a,index[scope,(p,'same' if o=='opposite' else o),c,m],'same')
        if scope=='all':
            total += a['windows']
    return total


def verify(root=METRICS):
    verify_joint(root)
    meta,original = archive(root,'joint_849')
    manifest,data = archive(root,'direction_855')
    p = manifest['plan']
    expected = sha256(json.dumps(meta['plan'],sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    if (p['experiment']!='direction855' or p['baseline']!=expected or tuple(p['scales'])!=SCALES
            or p['directions']!=[list(d) for d in DIRECTIONS] or tuple(p['velocities'])!=CASES
            or any(p[k]!=meta['plan'][k] for k in ('repeats','threshold','window','split'))):
        raise ValueError('unexpected direction experiment')
    n = reconcile(data,original,p['clips'],p['repeats'])
    if n!=103680 or manifest['windows']!=n:
        raise ValueError('incomplete direction study')
    return n


if __name__=='__main__':
    print('Verified direction comparisons',verify())
