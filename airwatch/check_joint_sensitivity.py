"""Audit paired first responses and fitted change accuracy against the prior archive."""
from hashlib import sha256
from itertools import product
import json
import math

from . import check_dose,check_sustained
from .check_archive import METRICS,read,rows,verify_files
from .check_joint_controls import CHANNELS,POLICIES
from .check_memory import gain
from .check_sustained import GRID,STRESS

EXTRA = ('raw_change','attached','exact','optical_5m','jump_5m','mean_5m','better')


def cell(r,n=320):
    a = check_sustained.cell(r,n)
    a.update({k:int(r[k]) for k in EXTRA})
    fit = a['attached']
    if (not 0<=fit<=min(a['signed'],a['raw_change']) or a['raw_change']>a['raw']
            or any(not 0<=a[k]<=fit for k in EXTRA[2:])
            or a['optical_5m']-a['mean_5m']>a['better']
            or r['method'] not in CHANNELS and a['raw_change']):
        raise ValueError('wrong change denominator')
    for k in ('onset_error','jump_error','optical_error','mean_onset_error'):
        lo,hi = r[k+'_p50'],r[k+'_p95']
        if not fit:
            if lo or hi:
                raise ValueError('empty fit has estimates')
        elif not 0<=float(lo)<=float(hi)<math.inf:
            raise ValueError('invalid fit error')
    if fit and a['exact']*2>fit and float(r['onset_error_p50'])!=0.:
        raise ValueError('wrong onset summary')
    return a


def verify(root=METRICS):
    check_sustained.verify(root)
    folder = root/'joint_876'
    old = root/'sustained_874'
    verify_files(folder)
    obj = read(folder/'manifest.json')
    plan = obj['plan']
    tag = sha256(json.dumps(read(old/'manifest.json')['plan'],sort_keys=True,
                            separators=(',',':')).encode()).hexdigest()
    if (plan['prior']!=tag or plan['experiment']!='joint876' or plan['split']!='development'
            or plan['grid']!=[list(g) for g in GRID] or plan['channels']!=CHANNELS
            or plan['floor']!=[6.,.975,4.75] or plan['keep']!=8):
        raise ValueError('unexpected protocol')
    def key(r):
        return r['condition'],int(r['delay_ms']),r['method'],r['direction'],int(r['metres'])
    previous = {key(r):r for r in rows(old/'summary.csv') if r['method']=='peak'}
    settings = list(product(check_dose.CONDITIONS,(0,200)))+[(c,0) for c in STRESS]
    expected = {(*s,m,*g) for s,m,g in product(settings,POLICIES,GRID)}
    index = {}
    quiet = {}
    for r in rows(folder/'summary.csv'):
        name = key(r)
        if name not in expected:
            raise ValueError('unexpected arm')
        expected.remove(name)
        a = cell(r)
        if name[2]=='peak' and any(r[k]!=v for k,v in previous[name].items()):
            raise ValueError('changed Peak decisions or errors')
        if quiet.setdefault(name[:3],a['quiet'])!=a['quiet']:
            raise ValueError('changed baseline within setting')
        index[name] = a
    if expected or len(index)*320!=obj['comparisons']:
        raise ValueError('missing comparisons')
    for (c,h,m,d,x),a in index.items():
        peak = index[c,h,'peak',d,x]
        floor = index[c,h,'floor',d,x]
        gain(a,peak,a['gained'],a['lost'])
        if a['raw']<floor['raw'] or a['quiet']>floor['quiet']:
            raise ValueError('missing floor response')
    return obj['comparisons']


if __name__=='__main__':
    print('Verified comparisons',verify())
