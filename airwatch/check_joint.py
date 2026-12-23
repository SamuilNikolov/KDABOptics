"""Reconcile crossed position and velocity comparisons with archived single-field results."""
from hashlib import sha256
from itertools import product
import json

from .check_archive import METRICS
from .check_delivery import archive,check_panels,partitions
from .check_rates import COUNTS,EXPOSURE,SCALES,verify as verify_rates

POSITIONS = ('noisy','north25','east25','up10','radial150','drift2','delay')
VELOCITIES = ('nominal','side2','side5','climb2','speed10','lag200')
EXTRA = ('common_votes','shared_quiet','lost_support','gained_support','original_quiet',
         'confirmed_on_original_quiet','both','gained','lost','shared_both','shared_gained',
         'shared_lost','error_delta_mps_n')


def reconcile(data,source,clips,repeats):
    parts = partitions(clips)
    sizes = {k:n for part in parts for k,n in part.items()}
    sizes['all'] = len(clips)
    expected = set(product(sizes,POSITIONS,VELOCITIES,SCALES))
    baseline = {(r['scope'],r['case'],r['scale']):r for r in source if str(r['noise'])=='True'
                and float(r['window_s'])==1. and float(r['threshold_mps'])==2.}
    index = {}
    for r in data:
        key = scope,p,c,s = r['scope'],r['position'],r['case'],r['scale']
        if key not in expected:
            raise ValueError('unexpected comparison')
        expected.remove(key)
        a = {k:int(r.get(k) or 0) for k in COUNTS+EXTRA}
        n = a['windows']
        if (min(a.values())<0 or n!=repeats*sizes[scope] or a['clips']!=sizes[scope]
                or a['opportunities']!=45*n or sum(a[k] for k in EXPOSURE[1:5])!=45*n
                or not 0<=a['no_estimate']<=a['no_votes']<=n
                or not n-a['no_votes']<=a['settled_votes']<=a['votes']<=a['verified']
                or a['alerts']!=a['first_unverified']+a['verified_first']
                or not a['paired_1mps']<=a['paired']<=a['confirmed']<=a['verified_first']<=a['alerts']<=n
                or not a['paired']<=a['quiet_usable']<=n-a['no_votes']):
            raise ValueError('invalid velocity or opportunity counts')
        if p=='noisy':
            base = baseline[scope,c,s]
            if any(int(base.get(k) or 0)!=a[k] for k in COUNTS):
                raise ValueError('changed archived control counts')
            for k in ('median_error_mps_p50','median_error_mps_p95','expected_mps_p50','settled_s_p50'):
                left,right = (None if row.get(k) in (None,'') else float(row[k]) for row in (base,r))
                if left!=right:
                    raise ValueError('changed baseline error or timing')
            if any(a[k] for k in ('lost','gained','lost_support','gained_support')):
                raise ValueError('control cannot differ from itself')
        for k in ('median_error_mps','expected_mps','tail_error_mps','lag_s'):
            if int(r[k+'_n'])!=n-a['no_estimate']:
                raise ValueError('wrong error denominator')
        if c!='nominal' and (int(r['first_s_n'])!=a['paired'] or int(r['settled_s_n'])!=a['paired']):
            raise ValueError('changed paired latency denominator')
        index[key] = a
    if expected:
        raise ValueError('absent comparison')
    check_panels(index,parts,COUNTS+EXTRA)
    total = 0
    for (scope,p,c,s),a in index.items():
        n = a['windows']
        original = index[scope,'noisy',c,s]
        control = index[scope,p,'nominal',s]
        if (any(a[k]!=control[k] for k in (*EXPOSURE,'quiet_usable','early','pending_early',
                                           'common_votes','shared_quiet','lost_support','gained_support'))
                or a['original_quiet']!=original['quiet_usable']
                or a['common_votes']+a['lost_support']!=n-original['no_votes']
                or a['common_votes']+a['gained_support']!=n-a['no_votes']
                or a['common_votes']+a['lost_support']+a['gained_support']>n
                or not a['common_votes']<=a['error_delta_mps_n']<=n-max(a['no_estimate'],original['no_estimate'])):
            raise ValueError('incorrect matched support')
        if (a['both']+a['gained']!=a['confirmed'] or a['both']+a['lost']!=original['confirmed']
                or a['both']+a['gained']+a['lost']>n
                or a['confirmed_on_original_quiet']>min(a['confirmed'],a['original_quiet'])
                or a['shared_quiet']>min(a['quiet_usable'],a['original_quiet'],a['common_votes'])
                or a['shared_both']+a['shared_gained']+a['shared_lost']>a['shared_quiet']
                or a['shared_both']+a['shared_gained']>a['paired']
                or a['shared_both']+a['shared_lost']>original['paired']
                or any(a['shared_'+k]>a[k] for k in ('both','gained','lost'))):
            raise ValueError('incorrect response partition')
        if scope=='all':
            total += n
    return total


def verify(root=METRICS):
    verify_rates(root)
    manifest,data = archive(root,'joint_849')
    base,source = archive(root,'rates_842')
    p = manifest['plan']
    canonical = json.dumps(base['plan'],sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    if (p['experiment']!='joint849' or p['split']!='development' or p['repeats']!=12
            or tuple(p['positions'])!=POSITIONS or tuple(p['velocities'])!=VELOCITIES
            or tuple(p['scales'])!=SCALES or p['window']!=1. or p['threshold']!=2.
            or p['baseline']!=sha256(canonical).hexdigest()):
        raise ValueError('unexpected joint protocol')
    n = reconcile(data,source,p['clips'],p['repeats'])
    if n!=24192 or manifest['windows']!=n:
        raise ValueError('incorrect study size')
    return n


if __name__=='__main__':
    print('Verified joint comparisons',verify())
