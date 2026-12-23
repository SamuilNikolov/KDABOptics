"""Reconcile signed component archives, including subgroup and reference counts."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
import math

from .check_archive import METRICS, read, rows, verify_files
from .check_delivery import partitions, check_panels

SOURCES = dict(cadence=('components_863','recorded_clock_846'),native=('components_864','pose_843'))
CASES = ('noisy','up10','down10','up25','delay','up_delay','ground150','ground500',
         'up_ground150','up_reverse150','up_ground500')
MATCH = dict(up=dict(up10='noisy',down10='noisy',up25='noisy',up_delay='delay',
                     up_ground150='ground150',up_reverse150='ground150',up_ground500='ground500'),
             depth=dict(ground150='noisy',ground500='noisy',up_ground150='up10',
                        up_reverse150='down10',up_ground500='up10'))
FIELDS = ('windows','valid','unknown','wrong','unavailable','outside','raw','confirmed',
          'correct','reversed','false_sign','covered','quiet','common','paired',
          'paired_within_2m','paired_within_25m')
SCALE = ('fits_limits','scale_ok','angle_ok','paired_inside','missed_interval_inside')


def cells(r,n):
    axis,c = r['axis'],r['case']
    span = r['method']=='span'
    keys = FIELDS+SCALE if span else FIELDS
    a = {k:int(r[k]) for k in keys}
    v = a['valid']
    if (a['windows']!=n or min(a.values())<0 or max(a.values())>n
            or v+sum(a[k] for k in ('unknown','wrong','unavailable','outside'))!=n
            or a['confirmed']!=a['correct']+a['reversed']+a['false_sign']
            or not 0<=a['raw']-a['confirmed']<=a['wrong']+a['unknown']
            or not a['paired_within_2m']<=a['paired_within_25m']<=a['paired']<=a['correct']<=a['confirmed']<=v
            or not max(a['paired'],v+a['quiet']-n)<=a['common']<=min(v,a['quiet'])
            or a['paired']<a['common']+a['correct']-v or a['covered']>v
            or c in MATCH[axis] and a['false_sign']
            or c not in MATCH[axis] and (a['quiet'] or a['confirmed']!=a['false_sign']
                                        or a['covered']+a['false_sign']!=v)):
        raise ValueError('invalid signed outcomes')
    if span and (not max(0,a['scale_ok']+a['angle_ok']-v)<=a['fits_limits']<=min(a['scale_ok'],a['angle_ok'])
                 or max(a['scale_ok'],a['angle_ok'])>v
                 or a['paired_inside']>min(a['paired'],a['fits_limits'])
                 or a['missed_interval_inside']>min(v-a['covered'],a['fits_limits'])):
        raise ValueError('inconsistent optical audits')
    for k in (k[:-2] for k in r if k.endswith('_n') and r[k]!=''):
        lo,hi = r[k+'_p50'],r[k+'_p95']
        if (int(r[k+'_n'])!=v or not v and (lo or hi)
                or v and not -math.inf<float(lo)<=float(hi)<math.inf):
            raise ValueError('bad component quantiles')
    return a


def verify(source,root=METRICS):
    study,old = SOURCES[source]
    folder = root/study
    for d in (folder,root/old,root/'elevation_857'):
        verify_files(d)
    manifest = read(folder/'manifest.json')
    plan = manifest['plan']
    prior = read(root/old/'manifest.json')['plan']
    encoded = json.dumps(prior,sort_keys=True,separators=(',',':')).encode()
    if (plan['prior']!=sha256(encoded).hexdigest() or plan['source']!=source
            or plan['experiment']!=study.replace('_','') or plan['split']!='development'
            or plan['clips']!=prior['clips'] or plan['arms']!=prior.get('arms',{})
            or plan['controls']!=MATCH or set(plan['cases'])!=set(CASES) or plan['endpoint']!=73
            or plan['fractions']!=[0.,.05,.1,.15,.2]):
        raise ValueError('unexpected component plan')
    if source=='cadence':
        groups = partitions(plan['clips'])
    else:
        def label(arm,k):
            return str(arm['width'])+'_'+arm['method']+('_'+arm[k] if k else '')
        groups = [Counter(label(a,k) for a in plan['arms'].values()) for k in (None,'phase','actor')]
    sizes = {k:12*v for group in groups for k,v in group.items()}
    sizes['all'] = len(plan['clips'])*12
    settings = [('bearing','up',f) for f in (50.,200.,500.)]
    settings += [('span',k,f) for k in ('up','depth') for f in plan['fractions']]
    expected = set(product(sizes,CASES,settings))
    ref = {(r['case'],float(r['cap_m'])):r for r in rows(root/'elevation_857'/'summary.csv')
           if r['scope']=='all' and float(r['duration'])==6.}
    index = {}
    for r in rows(folder/'summary.csv'):
        s,c = r['scope'],r['case']
        method,axis,f = r['method'],r['axis'],float(r['allowance'])
        key = (s,c,(method,axis,f))
        if key not in expected:
            raise ValueError('unexpected component cell')
        expected.remove(key)
        a = cells(r,sizes[s])
        if source=='cadence' and s=='all' and method=='bearing' and (c,f) in ref:
            if any(a[k]!=int(ref[c,f][k]) for k in FIELDS if k in ref[c,f]):
                raise ValueError('bearing archive drift')
        index[key] = a
    n = len(CASES)*sizes['all']
    if expected or n!=manifest['windows'] or n!=(3168 if source=='cadence' else 10560):
        raise ValueError('incomplete component replay')
    check_panels(index,groups,FIELDS)
    check_panels({k:v for k,v in index.items() if k[2][0]=='span'},groups,SCALE)
    for (s,c,(m,k,f)),a in index.items():
        if c in MATCH[k]:
            control = index[s,MATCH[k][c],(m,k,f)]
            if a['quiet']!=control['valid']-control['confirmed']:
                raise ValueError('different controls')
        levels = plan['fractions'] if m=='span' else [50.,200.,500.]
        if f!=levels[0]:
            b = index[s,c,(m,k,levels[levels.index(f)-1])]
            if (a['valid']!=b['valid'] or a['covered']<b['covered']
                    or any(a[q]>b[q] for q in ('raw','confirmed','correct','reversed'))
                    or m=='span' and (a['fits_limits']<b['fits_limits'] or a['scale_ok']<b['scale_ok'])):
                raise ValueError('non-nested error allowances')
    return n


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',choices=SOURCES)
    print('Verified component windows',verify(p.parse_args().source))
