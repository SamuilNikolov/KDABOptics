"""Independently audit the slow covariance and abrupt change comparison."""
from collections import defaultdict
from hashlib import sha256
import json

from . import check_persistent
from .check_archive import METRICS,read,rows,verify_files
from .check_rapid import FIELDS

CHANNELS = dict(change5=[5.,4.,None],change4=[4.,3.,None],joint5=[5.,4.,'nominal'],
                joint4=[4.,3.,'nominal'],joint_soft=[4.,3.,'soft'],joint3=[3.,3.,'peak'])
POLICIES = ('peak','floor',*CHANNELS)


def reconcile(data,summary,old):
    ref = {(r['actor'],r['seed'],r['condition']):r for r in old if r['policy']=='peak'}
    expected = {(*k,m) for k in ref for m in POLICIES}
    groups = defaultdict(list)
    active = {}
    for r in data:
        key = a,i,c,m = tuple(r[k] for k in ('actor','seed','condition','policy'))
        if key not in expected:
            raise ValueError('unexpected circuit')
        expected.remove(key)
        values = {k:int(r[k]) for k in FIELDS}
        active[key] = values['active']
        if (any(r[k]!=ref[a,i,c][k] for k in (FIELDS if m=='peak' else FIELDS[:3]))
                or not 0<=values['clusters']<=values['episodes']<=values['active']<=values['measured']
                or bool(values['active'])!=bool(values['clusters'])):
            raise ValueError('unpaired support or invalid counts')
        for scope in ('all',a):
            groups[scope,c,m].append(values)
    if expected:
        raise ValueError('missing circuits')
    for k in ref:
        count = {m:active[(*k,m)] for m in POLICIES}
        if (count['floor']!=min(count.values()) or count['change5']>count['change4']
                or not count['joint5']<=count['joint4']<=count['joint_soft']):
            raise ValueError('inconsistent votes')
    for r in summary:
        key = r['scope'],r['condition'],r['policy']
        if key not in groups:
            raise ValueError('unexpected summary')
        g = groups.pop(key)
        v = {k:sum(a[k] for a in g) for k in FIELDS}
        if (len(g)!=int(r['runs']) or any(int(r[k])!=v[k] for k in FIELDS)
                or int(r['any_response'])!=sum(bool(a['episodes']) for a in g)
                or float(r['measured_fraction'])!=round(v['measured']/v['packets'],7)
                or float(r['active_fraction'])!=round(v['active']/v['measured'],7)
                or any(float(r[k+'_per_hour'])!=round(v[k]/(v['packets']/18000.),6)
                       for k in ('episodes','clusters'))):
            raise ValueError('incorrect summary')
    if groups:
        raise ValueError('missing summary')
    return len(active)


def verify(root=METRICS):
    folder = root/'joint_875'
    old = root/'persistent_873'
    check_persistent.verify(root)
    verify_files(folder)
    obj = read(folder/'manifest.json')
    plan = obj['plan']
    tag = sha256(json.dumps(read(old/'manifest.json')['plan'],sort_keys=True,
                            separators=(',',':')).encode()).hexdigest()
    if (plan['prior']!=tag or plan['channels']!=CHANNELS or plan['floor']!=[6.,.975,4.75]
            or plan['keep']!=8 or plan['experiment']!='joint875' or plan['split']!='development'):
        raise ValueError('unexpected protocol')
    n = reconcile(rows(folder/'circuits.csv'),rows(folder/'summary.csv'),rows(old/'circuits.csv'))
    if n!=12000 or n!=obj['comparisons']:
        raise ValueError('wrong total')
    return n


if __name__=='__main__':
    print('Verified comparisons',verify())
