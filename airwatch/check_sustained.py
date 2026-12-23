"""Check complete paired follow-up denominators and the shared directional baselines."""
from hashlib import sha256
from itertools import product
import json
import math

from . import check_dose
from .check_archive import METRICS,read,rows,verify_files
from .check_memory import gain
from .check_persistent import POLICIES,STRESS

GRID = (('control',0),*product(('az0','az45','up','lateral'),check_dose.SIZES),('radial',150))
COUNTS = ('windows','quiet','raw','paired','signed','by_2s','by_5s','gained','lost','secondary',
          'followed','still_active','improved','initial_5m','follow_5m')


def cell(r,n=320):
    a = {k:int(r[k]) for k in COUNTS}
    v,s,f = a['paired'],a['signed'],a['followed']
    if (a['windows']!=n or min(a.values())<0 or max(a.values())>n
            or not a['by_2s']<=a['by_5s']<=f<=s<=v<=min(a['quiet'],a['raw'])
            or a['secondary']>s or r['method']=='peak' and (a['secondary'] or a['gained'] or a['lost'])
            or r['direction'] in ('control','radial') and v
            or r['direction']=='control' and a['quiet']+a['raw']>n
            or max(a[k] for k in ('still_active','improved','initial_5m','follow_5m'))>f
            or a['follow_5m']-a['initial_5m']>a['improved']):
        raise ValueError('incorrect matched counts')
    for k in ('first_s','first_estimate','first_error','actual','instant_error',
              'initial_matched','follow_error','follow_estimate','follow_s'):
        denominator = f if k.startswith('follow_') or k=='initial_matched' else s
        lo,hi = r[k+'_p50'],r[k+'_p95']
        if not denominator:
            if lo or hi:
                raise ValueError('missing follow-up counted as a measurement')
        elif (not 0<=float(lo)<=float(hi)<math.inf
              or k in ('first_s','follow_s') and float(hi)>=9.
              or k=='actual' and float(hi)>float(r['metres'])+1.e-5):
            raise ValueError('invalid measured quantiles')
    return a


def verify(root=METRICS):
    check_dose.verify(root)
    folder = root/'sustained_874'
    verify_files(folder)
    old = root/'dose_866'
    obj = read(folder/'manifest.json')
    plan = obj['plan']
    tag = sha256(json.dumps(read(old/'manifest.json')['plan'],sort_keys=True,
                            separators=(',',':')).encode()).hexdigest()
    if (plan['baseline']!=tag or plan['experiment']!='sustained874' or plan['split']!='development'
            or plan['follow_s']!=2.2 or plan['grid']!=[list(a) for a in GRID]
            or plan['stress']!=STRESS or plan['policies']!=POLICIES):
        raise ValueError('wrong plan')
    def key(r):
        return r['condition'],int(r['delay_ms']),r['method'],r['direction'],int(r['metres'])
    ref = {key(r):r for r in rows(old/'summary.csv') if r['scope']=='all'}
    arms = list(product(check_dose.CONDITIONS,(0,200)))+[(c,0) for c in STRESS]
    expected = {(*a,m,*d) for a,m,d in product(arms,POLICIES,GRID)}
    index = {}
    quiet = {}
    for r in rows(folder/'summary.csv'):
        k = key(r)
        c,h,m,d,x = k
        if k not in expected:
            raise ValueError('unexpected or repeated cell')
        expected.remove(k)
        a = cell(r)
        if quiet.setdefault(k[:3],a['quiet'])!=a['quiet']:
            raise ValueError('quiet control changed')
        if c not in STRESS and m in ('fast','peak') and any(
                a[f]!=int(ref[k][f]) for f in check_dose.FIELDS if f!='covered'):
            raise ValueError('changed original counts')
        index[k] = a
    if expected or len(index)*320!=obj['comparisons']:
        raise ValueError('incomplete timing comparisons')
    for (c,h,m,d,x),a in index.items():
        peak = index[c,h,'peak',d,x]
        gain(a,peak,a['gained'],a['lost'])
        if a['raw']<peak['raw'] or a['quiet']>peak['quiet'] or a['gained']>a['secondary']:
            raise ValueError('changed primary votes')
    return obj['comparisons']


if __name__=='__main__':
    print('Verified timing comparisons',verify())
