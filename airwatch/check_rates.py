"""Audit per-packet accounting, paired controls and velocity denominators offline."""
from itertools import product

from .check_archive import METRICS
from .check_delivery import archive,check_panels,partitions

CASES = ('nominal','side1','side2','side5','climb2','climb5','speed10','course5','radial10',
         'east3','north3','lag200')
SCALES = ('reported','span')
THRESHOLDS = (1.,2.,4.)
WINDOWS = (.4,1.,2.)
EXPOSURE = ('opportunities','verified','unverified','withheld','late','votes','settled_votes',
            'no_estimate','no_votes')
COUNTS = (*EXPOSURE,'windows','clips','early','pending_early','first_unverified','settled_unverified',
          'alerts','verified_first','confirmed','quiet_usable','paired','paired_1mps','correct_sign')


def reconcile(data,clips,repeats):
    parts = partitions(clips)
    sizes = {s:n for part in parts for s,n in part.items()}
    keys = set(product(['all'],(True,False),WINDOWS,SCALES,THRESHOLDS,CASES))
    keys.update(product(sizes,[True],[1.],SCALES,[2.],CASES))
    sizes['all'] = len(clips)
    index = {}
    for r in data:
        raw = str(r['noise'])
        if raw not in ('True','False'):
            raise ValueError('unknown report condition')
        scope,noise,w,s,t,c = (r['scope'],raw=='True',float(r['window_s']),r['scale'],
                                float(r['threshold_mps']),r['case'])
        key = scope,noise,w,s,t,c
        if key not in keys:
            raise ValueError('unexpected velocity arm')
        keys.remove(key)
        a = {k:int(r.get(k) or 0) for k in COUNTS}
        index[key] = a
        n = a['windows']
        if (n!=sizes[scope]*(repeats if noise else 2) or a['clips']!=sizes[scope]
                or min(a.values())<0 or a['opportunities']!=45*n
                or sum(a[k] for k in ('verified','unverified','withheld','late'))!=45*n
                or not n-a['no_votes']<=a['settled_votes']<=a['votes']<=a['verified']
                or not a['no_estimate']<=a['no_votes']<=n):
            raise ValueError('wrong velocity sample accounting')
        if (not a['pending_early']<=a['early']<=n or a['first_unverified']+a['verified_first']!=a['alerts']
                or not a['paired_1mps']<=a['paired']<=a['confirmed']<=a['verified_first']<=a['alerts']<=n
                or a['settled_unverified']>a['alerts'] or a['confirmed']>n-a['no_votes']
                or not a['paired']<=a['quiet_usable']<=n-a['no_votes']):
            raise ValueError('invalid alert counts')
        estimates = n-a['no_estimate']
        for k in ['median_error_mps','expected_mps']+(['lag_s','tail_error_mps'] if scope=='all' else []):
            if int(r[k+'_n'])!=estimates:
                raise ValueError('incorrect error denominator')
        if c in ('nominal','radial10') and estimates and float(r['expected_mps_p95'])!=0.:
            raise ValueError('radial negative control implies transverse motion')
        if c!='nominal':
            if a['paired']!=int(r['first_s_n']) or a['paired']!=int(r['settled_s_n']):
                raise ValueError('timing denominator mismatch')
            if a['paired'] and not w/2-1.e-5<=float(r['first_s_p50'])<=float(r['settled_s_p50'])<=9.:
                raise ValueError('invalid response time')
        if c.startswith(('side','climb')) and (int(r['signed_mps_n'])!=estimates
                                               or a['correct_sign']>estimates):
            raise ValueError('bad signed estimate counts')
    if keys:
        raise ValueError('missing velocity arms')
    total = 0
    panels = {}
    for (scope,noise,w,s,t,c),a in index.items():
        ref = index[scope,noise,w,s,t,'nominal']
        if any(a[k]!=ref[k] for k in (*EXPOSURE,'early','pending_early','quiet_usable')):
            raise ValueError('velocity injection changed camera exposure or controls')
        if scope=='all':
            total += a['windows']
            base = index[scope,noise,w,s,1.,c]
            if any(a[k]!=base[k] for k in EXPOSURE) or a['alerts']>base['alerts']:
                raise ValueError('threshold unexpectedly changed measurements')
        if noise and w==1. and t==2.:
            panels[scope,s,c] = a
    check_panels(panels,parts,COUNTS)
    return total


def verify(root=METRICS):
    manifest,data = archive(root,'rates_842')
    plan = manifest['plan']
    if (plan['experiment']!='rates842' or plan['repeats']!=12 or plan['clean_seeds']!=[0,1]
            or plan['split']!='development' or tuple(plan['windows_s'])!=WINDOWS
            or tuple(plan['thresholds_mps'])!=THRESHOLDS or tuple(plan['cases'])!=CASES
            or tuple(plan['scales'])!=SCALES):
        raise ValueError('wrong velocity experiment')
    n = reconcile(data,plan['clips'],plan['repeats'])
    if n!=72576 or n!=manifest['windows']:
        raise ValueError('incorrect study size')
    return n


if __name__=='__main__':
    print('Verified velocity windows',verify())
