"""Verify recorded change evidence against the earlier optical-association audit."""
from hashlib import sha256
from itertools import product
import json
import math

from . import check_anchor
from .check_archive import METRICS,read,rows,verify_files
from .check_delivery import partitions,check_panels
from .check_joint_controls import CHANNELS,POLICIES

BASE = ('windows','eligible','quiet','early','raw','wrong','unknown','checked','signed')
COUNTS = (*BASE,'raw_change','by_2s','attached','fits','exact','jump_5m','optical_5m',
          'mean_5m','followed','initial_5m','follow_5m')


def cell(r,n):
    a = {k:int(r[k]) for k in COUNTS}
    fit,s,f = a['fits'],a['signed'],a['followed']
    if (a['windows']!=n or min(a.values())<0 or max(a.values())>n
            or a['raw']!=a['unknown']+a['wrong']+a['checked']
            or not a['by_2s']<=s<=min(a['quiet'],a['checked'],a['eligible'])
            or not a['attached']<=min(s,a['raw_change']) or a['raw_change']>a['raw']
            or r['method'] not in CHANNELS and a['raw_change']
            or r['case'] in ('noisy','delay','radial150') and s
            or fit!=(0 if r['case']=='drift2' else a['attached'])
            or max(a[k] for k in ('exact','jump_5m','optical_5m','mean_5m'))>fit
            or not max(a['initial_5m'],a['follow_5m'])<=f<=s):
        raise ValueError('inconsistent counts')
    for k,count in [('age_s',int(r['age_s_n'])),('t',s),('current_error',s),('rolling_error',s),
                    ('unique',fit),('jump_error',fit),('mean_error',fit),('optical_error',fit),
                    ('initial_matched',f),('follow_error',f)]:
        lo,hi = r[k+'_p50'],r[k+'_p95']
        if (int(r[k+'_n'])!=count or not 0<=count<=s or not count and (lo or hi)
                or count and not 0<=float(lo)<=float(hi)<math.inf
                or count and k=='unique' and float(hi)>9.):
            raise ValueError('invalid size or quantiles')
    return a


def verify(root=METRICS):
    check_anchor.verify(root)
    folder = root/'recorded_877'
    old = root/'anchor_872'
    verify_files(folder)
    obj = read(folder/'manifest.json')
    plan = obj['plan']
    prior = read(old/'manifest.json')['plan']
    tag = sha256(json.dumps(prior,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if (plan['prior']!=tag or plan['experiment']!='recorded877' or plan['split']!='development'
            or plan['follow']!=2.2 or plan['channels']!=CHANNELS or plan['floor']!=[6.,.975,4.75]
            or plan['keep']!=8 or plan['tasks']!=prior['tasks']):
        raise ValueError('different protocol')
    parts = partitions(prior['clips'])
    sizes = {s:12*n for part in parts for s,n in part.items()}
    sizes['all'] = 288
    def key(r):
        return r['scope'],r['profile'],r['case'],r['method']
    ref = {key(r):r for r in rows(old/'summary.csv') if r['method']=='peak'}
    expected = {(*k[:3],m) for k,m in product(ref,POLICIES)
                if k[0]=='all' or k[1]=='continuous'}
    index = {}
    for r in rows(folder/'summary.csv'):
        k = s,p,c,m = key(r)
        if k not in expected:
            raise ValueError('unexpected panel')
        expected.remove(k)
        a = cell(r,sizes[s])
        previous = ref[s,p,c,'peak']
        if (a['eligible']!=int(previous['eligible']) or m=='peak' and
                (any(a[j]!=int(previous[j]) for j in BASE) or a['by_2s']!=int(previous['signed_2s']))):
            raise ValueError('changed original comparison')
        index[k] = a
    n = sum(a['windows'] for k,a in index.items() if k[0]=='all')
    if expected or n!=147456 or n!=obj['comparisons']:
        raise ValueError('missing recorded comparisons')
    check_panels({k:a for k,a in index.items() if k[1]=='continuous'},parts,COUNTS)
    for (s,p,c,m),a in index.items():
        b = index[s,p,'noisy',m]
        if a['quiet']!=b['quiet'] or a['early']!=b['early'] or a['raw']<index[s,p,c,'floor']['raw']:
            raise ValueError('inconsistent reference support')
    return n


if __name__=='__main__':
    print('Verified comparisons',verify())
