"""Verify matched exposure and episode denominators in the sustained support archive."""
from collections import defaultdict
from hashlib import sha256
from itertools import product
import json

from . import check_memory
from .check_archive import METRICS,read,rows,verify_files
from .check_rapid import FIELDS

POLICIES = dict(fast=['fast',2,2],peak=['peak',2,2],nominal11=['nominal',11,11],
                nominal21=['nominal',21,21],moderate11=['moderate',11,7],
                moderate21=['moderate',21,12],screened11=['screened',11,5],strict11=['strict',11,5])
STRESS = dict(quick6=[6.,.4,0.],middle6=[6.,.65,0.],long3=[3.,.975,0.],
              long6=[6.,.975,0.],timed6=[6.,.9,.04],timed_quick6=[6.,.4,.04])


def reconcile(data,summary,old):
    ref = {(r['actor'],r['seed'],r['condition'],r['policy']):r for r in old}
    roster = {k[:2] for k in ref}
    expected = {(*k[:3],m) for k in ref for m in POLICIES}
    expected.update((*k,c,m) for k,c,m in product(roster,STRESS,POLICIES))
    idx = {}
    groups = defaultdict(list)
    for r in data:
        key = a,i,c,m = tuple(r[k] for k in ('actor','seed','condition','policy'))
        if key not in expected:
            raise ValueError('unexpected or duplicate circuit')
        expected.remove(key)
        original = ref[a,i,'matched' if c in STRESS else c,m if m in ('peak','fast') else 'peak']
        fields = FIELDS if c not in STRESS and m in ('peak','fast') else FIELDS[:3]
        counts = {k:int(r[k]) for k in FIELDS}
        idx[key] = counts
        if (any(int(original[k])!=counts[k] for k in fields)
                or not 0<=counts['clusters']<=counts['episodes']<=counts['active']<=counts['measured']
                or bool(counts['active'])!=bool(counts['clusters'])):
            raise ValueError('exposure or original counts changed')
        for scope in ('all',a):
            groups[scope,c,m].append(counts)
    if expected:
        raise ValueError('incomplete set')
    for (a,i,c,m),counts in idx.items():
        if counts['active']<idx[a,i,c,'peak']['active']:
            raise ValueError('Peak responses lost')
        for short,long in [('nominal11','nominal21'),('screened11','strict11')]:
            if m==long and counts['active']>idx[a,i,c,short]['active']:
                raise ValueError('non-nested sustained rule')
    for r in summary:
        key = r['scope'],r['condition'],r['policy']
        if key not in groups:
            raise ValueError('unexpected panel')
        g = groups.pop(key)
        total = {k:sum(a[k] for a in g) for k in FIELDS}
        if (any(int(r[k])!=v for k,v in total.items()) or len(g)!=int(r['runs'])
                or sum(a['episodes']>0 for a in g)!=int(r['any_response'])
                or any(float(r[k+'_per_hour'])!=round(total[k]/(total['packets']/18000.),6)
                       for k in ('episodes','clusters'))
                or float(r['active_fraction'])!=round(total['active']/total['measured'],7)
                or float(r['measured_fraction'])!=round(total['measured']/total['packets'],7)):
            raise ValueError('incorrect panel')
    if groups:
        raise ValueError('missing summaries')
    return len(idx)


def verify(root=METRICS):
    folder = root/'persistent_873'
    old = root/'memory_870'
    check_memory.verify('controls',root)
    verify_files(folder)
    obj = read(folder/'manifest.json')
    plan = obj['plan']
    tag = sha256(json.dumps(read(old/'manifest.json')['plan'],sort_keys=True,
                            separators=(',',':')).encode()).hexdigest()
    if (plan['prior']!=tag or plan['policies']!=POLICIES or plan['stress']!=STRESS
            or plan['experiment']!='persistent873' or plan['split']!='development'):
        raise ValueError('unexpected protocol')
    n = reconcile(rows(folder/'circuits.csv'),rows(folder/'summary.csv'),rows(old/'circuits.csv'))
    if n!=12000 or n!=obj['comparisons']:
        raise ValueError('wrong total')
    return n


if __name__=='__main__':
    print('Verified comparisons',verify())
