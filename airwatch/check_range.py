"""Reconcile native range comparisons with original paired exposure inventory."""
from hashlib import sha256
from itertools import product
import json
import math

from .check_archive import METRICS,read,rows,verify_files
from .check_pose import ANALYZERS,PARTS,WIDTHS,verify as verify_pose

CASES = ('noisy','delay','side25','radial25','radial50','radial100','radial150')
HALVES = (3,5,8)
METHODS = ('medians','trend','robust')
RULES = ('size','joint')
FIELDS = ('windows','views','early','quiet','alerts','verified','localized','common','known',
          'known_alerts','unstable','unavailable','paired','correct_sign','within_quarter',
          'known_error_m_n','peak_error_m_n','first_error_m_n','delay_s_n')


def counts(r,repeats):
    a = {k:int(r.get(k) or 0) for k in FIELDS}
    n = a['windows']
    views = 20 if r['scope']=='all' else 10
    if (a['views']!=views or n!=views*repeats or int(r['trajectories'])!=views//5
            or min(a.values())<0 or a['quiet']+a['early']>n
            or not a['within_quarter']<=a['correct_sign']<=a['paired']<=a['localized']<=a['verified']<=a['alerts']<=n
            or not a['paired']<=a['common']<=a['known']<=n-a['unstable']
            or not a['localized']<=a['known_alerts']<=min(a['known'],a['alerts'])
            or max(a['known'],a['verified'])>n-a['unavailable']
            or a['paired']>a['quiet']):
        raise ValueError('inconsistent range coverage')
    if r['case']=='noisy' and (a['common']!=a['known'] or
            not max(a['early'],a['alerts'])<=n-a['quiet']<=a['early']+a['alerts']):
        raise ValueError('inconsistent quiet controls')
    if (a['known_error_m_n']!=(0 if r['case']=='delay' else a['known'])
            or a['paired'] and not r['case'].startswith('radial')
            or a['paired']!=a['delay_s_n'] or a['first_error_m_n']!=a['paired']
            or a['peak_error_m_n']>a['paired']
            or r['rule']=='joint' and a['peak_error_m_n']!=a['paired']):
        raise ValueError('wrong range error denominator')
    for label in ('known_error_m','peak_error_m','first_error_m','delay_s'):
        q = [r.get(label+k) for k in ('_p50','_p95')]
        if a[label+'_n']:
            x,y = map(float,q)
            if not 0<=x<=y<math.inf:
                raise ValueError('invalid error percentiles')
        elif any(q):
            raise ValueError('unexpected quantile without measurements')
    return a


def reconcile(summary,repeats):
    keys = set(product(('all',*PARTS[0],*PARTS[1]),WIDTHS,ANALYZERS,HALVES,METHODS,RULES,CASES))
    index = {}
    for r in summary:
        key = (r['scope'],int(r['width']),r['analyzer'],int(r['half']),r['method'],r['rule'],r['case'])
        if key not in keys:
            raise ValueError('duplicate or unknown range arm')
        keys.remove(key)
        index[key] = counts(r,repeats)
    if keys:
        raise ValueError('missing range arms')
    total = 0
    for (s,w,m,h,k,rule,case),a in index.items():
        c = index[s,w,m,h,k,rule,'noisy']
        b = index[s,w,m,h,k,'size',case]
        if (any(c[f]!=a[f] for f in ('early','quiet'))
                or not max(0,a['known']+c['known']-a['windows'])<=a['common']<=c['known']
                or any(a[f]!=b[f] for f in ('known','common','unstable','unavailable'))
                or any(a[f]>b[f] for f in ('alerts','early','known_alerts'))
                or a['quiet']<b['quiet']):
            raise ValueError('inconsistent paired comparison')
        if s=='all':
            total += a['windows']
            for part in PARTS[:2]:
                if any(sum(index[g,w,m,h,k,rule,case][f] for g in part)!=a[f] for f in FIELDS):
                    raise ValueError('subgroup totals differ')
    return total


def verify(root=METRICS):
    verify_pose(root)
    folder = root/'range_850'
    verify_files(folder)
    ref = read(root/'pose_843'/'manifest.json')['plan']
    manifest = read(folder/'manifest.json')
    p = manifest['plan']
    original = sha256(json.dumps(ref,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    if (p['experiment']!='range850' or p['split']!='development' or p['paired_protocol']!=original
            or any(p[k]!=ref[k] for k in ('hz','repeats','arms','clips','source'))
            or tuple(p['cases'])!=CASES or tuple(p['methods'])!=METHODS
            or tuple(p['sizes'])!=HALVES or tuple(p['rules'])!=RULES):
        raise ValueError('different native pairing or design')
    n = reconcile(rows(folder/'summary.csv'),p['repeats'])
    if n!=120960 or n!=manifest['windows']:
        raise ValueError('wrong range window count')
    return n


if __name__=='__main__':
    print('Verified native range comparisons',verify())
