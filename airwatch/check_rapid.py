"""Reconcile changed scale factors and fixed optical support against the startup archives."""
import argparse
from collections import defaultdict
from hashlib import sha256
from itertools import product
import json

from .check_archive import METRICS,read,rows,verify_files
from . import check_startup, check_recorded_startup
from .check_recorded_region import STATES, reconcile

METHODS = ('nominal','roughness','sustained','fast','peak','buffered')
FIELDS = ('packets','opportunities','measured','active','episodes','clusters')


def controls(data, summary, original):
    prior = {(r['actor'],r['seed'],r['condition'],r['policy']):r for r in original}
    expected = {(*k[:3],m) for k in prior for m in METHODS}
    groups = defaultdict(list)
    index = {}
    for r in data:
        key = actor,seed,c,m = r['actor'],r['seed'],r['condition'],r['policy']
        if key not in expected:
            raise ValueError('wrong circuit')
        expected.remove(key)
        a = {k:int(r[k]) for k in FIELDS}
        index[key] = a
        ref = prior[actor,seed,c,m if m in METHODS[:2] else 'nominal']
        if (any(a[k]!=int(ref[k]) for k in (FIELDS if m in METHODS[:2] else FIELDS[:3]))
                or not 0<=a['clusters']<=a['episodes']<=a['active']<=int(ref['active'])
                or bool(a['clusters'])!=bool(a['active'])):
            raise ValueError('changed control exposure or results')
        for scope in ('all',actor):
            groups[scope,c,m].append(a)
    if expected:
        raise ValueError('missing controls')
    for actor,seed,c,m in index:
        if m!='peak':
            continue
        v = [index[actor,seed,c,k]['active'] for k in METHODS[2:]]
        if not v[3]<=v[2]<=min(v[:2]):
            raise ValueError('non-nested activity')
    for r in summary:
        key = r['scope'],r['condition'],r['policy']
        if key not in groups:
            raise ValueError('unknown or repeated control summary')
        group = groups.pop(key)
        a = {k:sum(v[k] for v in group) for k in FIELDS}
        if (any(a[k]!=int(r[k]) for k in FIELDS) or len(group)!=int(r['runs'])
                or sum(v['episodes']>0 for v in group)!=int(r['any_response'])
                or any(float(r[k+'_per_hour'])!=round(a[k]/(a['packets']/18000.),6)
                       for k in ('episodes','clusters'))
                or float(r['measured_fraction'])!=round(a['measured']/a['packets'],7)
                or float(r['active_fraction'])!=round(a['active']/a['measured'],7)):
            raise ValueError('incorrect circuit statistic')
    if groups:
        raise ValueError('missing circuit summaries')
    return len(data)


def images(data, reference, clips):
    n = reconcile(data,clips,12,METHODS)
    ref = {(r['scope'],r['case'],r['method']):r for r in reference}
    index = {(r['scope'],r['case'],r['method']):r for r in data}
    for (s,c,m),r in index.items():
        if m in METHODS[:2] and r!=ref[s,c,m]:
            raise ValueError('changed image reference')
        if m=='roughness':
            continue
        if any(r[k]!=ref[s,c,'nominal'][k] for k in (*STATES,'settled_samples','late_error_m_p50',
                                                     'late_truth_m_p50')):
            raise ValueError('changed image support')
        for k in ('raw','early','uncovered'):
            a,b,p,f = [int(index[s,c,v][k]) for v in METHODS[2:]]
            if not f<=p<=min(a,b):
                raise ValueError('non-nested image responses')
    return n


def verify(source, root=METRICS):
    if source not in ('controls','recorded'):
        raise ValueError('unknown study')
    visual = source=='recorded'
    ref = root/('recorded_startup_854' if visual else 'startup_853')
    folder = root/('rapid_859' if visual else 'rapid_858')
    (check_recorded_startup if visual else check_startup).verify(root)
    verify_files(folder)
    m = read(folder/'manifest.json')
    p = m['plan']
    base = read(ref/'manifest.json')['plan']
    prior = sha256(json.dumps(base,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    if (p['source']!=source or p['experiment']!=('rapid859' if visual else 'rapid858')
            or p['split']!='development' or p['baseline']!=prior or tuple(p['methods'])!=METHODS):
        raise ValueError('different rapid trial')
    data = rows(folder/'summary.csv')
    if visual:
        n = images(data,rows(ref/'summary.csv'),base['clips'])
    else:
        n = controls(rows(folder/'circuits.csv'),data,rows(ref/'circuits.csv'))
    if n!=m['comparisons'] or n!=(17280 if visual else 5400):
        raise ValueError('wrong comparison count')
    return n


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',choices=('controls','recorded'))
    print('Verified rapid comparisons',verify(p.parse_args().source))
