"""Audit fixed-depth change summaries and control counts without importing estimators."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
import math

from .check_archive import METRICS, read, rows, verify_files
from .check_delivery import partitions, check_panels

FILES = dict(cadence=('depth_868','components_863'),native=('depth_869','components_864'))
CASES = ('noisy','delay','side25','up10','step50','ground150','ground500','delay150','side150',
         'up_ground150','constant150','anchored150')
PAIRS = dict(step50='noisy',ground150='noisy',ground500='noisy',delay150='delay',
             side150='side25',up_ground150='up10',anchored150='constant150')
FIELDS = ('windows','valid','unknown','wrong','unavailable','raw','confirmed','false_sign',
          'correct','reversed','quiet','common','paired','paired_within_25m','covered',
          'inside','paired_inside','missed_inside')


def cell(row,n,expected,has_control):
    a = {k:int(row[k]) for k in FIELDS}
    v,s = a['valid'],a['confirmed']
    if (int(row['expected_magnitude'])!=expected or a['windows']!=n or min(a.values())<0
            or max(a.values())>n or v+a['unknown']+a['wrong']+a['unavailable']!=n
            or s!=a['correct']+a['reversed']+a['false_sign'] or s>v
            or not 0<=a['raw']-s<=a['unknown']+a['wrong']
            or not a['paired_within_25m']<=a['paired']<=a['correct']
            or not max(a['paired'],v+a['quiet']-n)<=a['common']<=min(v,a['quiet'])
            or a['paired']<a['common']+a['correct']-v or max(a['covered'],a['inside'])>v
            or not max(0,a['inside']-a['covered'])<=a['missed_inside']<=min(v-a['covered'],a['inside'])
            or not max(0,a['paired']+a['inside']-v)<=a['paired_inside']<=min(a['paired'],a['inside'])
            or expected and a['false_sign'] or not has_control and a['quiet']
            or not expected and (a['false_sign']!=s or s+a['covered']!=v)):
        raise ValueError('inconsistent depth counts')
    for key in ('error_m','width_m','bias_m','effective_fraction'):
        lo,hi = row[key+'_p50'],row[key+'_p95']
        if (int(row[key+'_n'])!=v or not v and (lo or hi)
                or v and not -math.inf<float(lo)<=float(hi)<math.inf):
            raise ValueError('bad depth quantiles')
    return a


def verify(source,root=METRICS):
    name,prior = FILES[source]
    d = root/name
    for folder in (d,root/prior):
        verify_files(folder)
    obj = read(d/'manifest.json')
    plan = obj['plan']
    old = read(root/prior/'manifest.json')['plan']
    tag = sha256(json.dumps(old,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if (plan['prior']!=tag or plan['experiment']!=name.replace('_','') or plan['source']!=source
            or plan['split']!='development' or plan['controls']!=PAIRS or set(plan['cases'])!=set(CASES)
            or plan['methods']!=['absolute','difference','ratio'] or plan['bounds']!=[0.,.25]
            or plan['fractions']!=[0.,.025,.05,.1,.2] or (plan['count'],plan['side'])!=(65,21)
            or any(plan[k]!=old[k] for k in ('clips','arms','endpoint','tasks'))):
        raise ValueError('wrong protocol')
    if source=='cadence':
        groups = partitions(plan['clips'])
    else:
        def label(a,k):
            return str(a['width'])+'_'+a['method']+('_'+a[k] if k else '')
        groups = [Counter(label(a,k) for a in plan['arms'].values()) for k in (None,'phase','actor')]
    sizes = {k:12*v for group in groups for k,v in group.items()}
    sizes['all'] = len(plan['clips'])*12
    keys = set(product(sizes,CASES,plan['methods'],plan['bounds'],plan['fractions']))
    index = {}
    for r in rows(d/'summary.csv'):
        key = r['scope'],r['case'],r['method'],float(r['clock_s']),float(r['fraction'])
        if key not in keys:
            raise ValueError('unexpected or duplicate cell')
        keys.remove(key)
        s,c,m,b,f = key
        target = dict(step50=50,ground500=500).get(c,150 if c in PAIRS else 0)
        if m=='absolute' and c in ('constant150','anchored150'):
            target = 150 if c=='constant150' else 300
        index[key] = cell(r,sizes[s],target,target in (50,150,500))
    if keys or obj['windows']!=sizes['all']*len(CASES):
        raise ValueError('missing rows')
    check_panels(index,groups,FIELDS)
    for (s,c,m,b,f),a in index.items():
        ctrl = PAIRS.get(c)
        if m=='absolute' and c in ('constant150','anchored150'):
            ctrl = 'noisy' if c=='constant150' else None
        if ctrl:
            matched = index[s,ctrl,m,b,f]
            if a['quiet']!=matched['valid']-matched['confirmed']:
                raise ValueError('wrong controls')
        same = index[s,c,'absolute',0.,0.]
        if any(a[k]!=same[k] for k in ('valid','wrong','unavailable','unknown')):
            raise ValueError('changed support')
        tighter = []
        if b:
            tighter.append(index[s,c,m,0.,f])
        if f:
            tighter.append(index[s,c,m,b,plan['fractions'][plan['fractions'].index(f)-1]])
        for q in tighter:
            if (a['covered']<q['covered'] or a['inside']<q['inside']
                    or any(a[k]>q[k] for k in ('raw','confirmed','correct','reversed'))):
                raise ValueError('non-nested bounds')
    return obj['windows']


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',choices=FILES)
    print('Verified depth windows',verify(p.parse_args().source))
