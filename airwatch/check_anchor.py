"""Reconcile the fixed first-response support and age-limit tables with Rapid859."""
from hashlib import sha256
from itertools import product
import json
import math

from .check_archive import METRICS,read,rows,verify_files
from .check_delivery import partitions,check_panels
from . import check_rapid
from .check_recorded_region import CASES as REFERENCE

CASES = (*REFERENCE,'side5','side15','side50','side100','side250','side500')
PROFILES = ('continuous','brief','expired','cold')
METHODS = ('fast','peak')
LIMITS = (0.,.5,1.,2.,4.,8.)
CLOCKS = ('age_s','continuous_s')
COUNTS = ('windows','eligible','prehistory','seen','unique','verified','early','quiet','raw',
          'confirmed','wrong','unknown','checked','paired','signed','signed_2s','signed_5s',
          'before','history','current_votes','with_anchor','consecutive','instant_5m','rolling_5m')
MATCH = ('windows','verified','eligible','early','quiet','raw','confirmed','paired')
BUDGET = ('raw','wrong','unknown','checked','signed','signed_2s')


def summary(row,n):
    a = {k:int(row[k]) for k in COUNTS}
    eligible,v,s = a['eligible'],a['verified'],a['signed']
    if (a['windows']!=n or min(a.values())<0 or max(a.values())>45*n
            or any(a[k]>n for k in COUNTS if k not in ('seen','unique','verified'))
            or not eligible<=v<=min(45*eligible,a['seen']) or a['unique']>a['seen']
            or not s<=a['paired']<=min(a['quiet'],a['confirmed'])
            or not a['checked']<=a['confirmed']<=min(eligible,a['raw'])
            or a['raw']!=a['wrong']+a['unknown']+a['checked']
            or not a['signed_2s']<=a['signed_5s']<=s<=a['checked']
            or not a['current_votes']<=a['consecutive']<=a['with_anchor']<=s
            or a['history']+a['current_votes']>s
            or a['before']>a['with_anchor'] or max(a['instant_5m'],a['rolling_5m'])>s
            or row['profile']=='cold' and (a['prehistory'] or a['early'])
            or row['case'] in ('noisy','delay','radial150') and s):
        raise ValueError('inconsistent support counts')
    for k in (*CLOCKS,'t','estimate_m','current_m','lower_m','error_m','current_error_m','target_m'):
        size = dict(age_s=a['with_anchor'],continuous_s=a['consecutive']).get(k,s)
        lo,hi = row[k+'_p50'],row[k+'_p95']
        if (int(row[k+'_n'])!=size or not size and (lo or hi)
                or size and not 0<=float(lo)<=float(hi)<math.inf):
            raise ValueError('incorrect quantiles')
    return a


def verify(root=METRICS):
    folder = root/'anchor_872'
    check_rapid.verify('recorded',root)
    verify_files(folder)
    obj = read(folder/'manifest.json')
    plan = obj['plan']
    old = root/'rapid_859'
    prior = read(old/'manifest.json')['plan']
    tag = sha256(json.dumps(prior,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if (plan['prior']!=tag or plan['split']!='development' or plan['experiment']!='anchor872'
            or tuple(plan['cases'])!=CASES or tuple(plan['visibility'])!=PROFILES
            or tuple(plan['methods'])!=METHODS or tuple(plan['limits'])!=LIMITS
            or plan['clips']!=read(root/'cadence_836'/'manifest.json')['plan']['clips']
            or plan['gate_deg']!=.35 or plan['visual_gap']!=.65):
        raise ValueError('different protocol')
    prior_rows = {(r['scope'],r['case'],r['method']):r for r in rows(old/'summary.csv')}
    parts = partitions(plan['clips'])
    sizes = {s:12*n for part in parts for s,n in part.items()}
    sizes['all'] = 288
    expected = set(product(sizes,PROFILES,CASES,METHODS))
    index = {}
    for r in rows(folder/'summary.csv'):
        key = s,p,c,m = (r['scope'],r['profile'],r['case'],r['method'])
        if key not in expected:
            raise ValueError('unknown or repeated summary')
        expected.remove(key)
        a = summary(r,sizes[s])
        if p=='continuous' and c in REFERENCE:
            prev = prior_rows[s,c,m]
            if any(a[k]!=int(prev[k]) for k in MATCH):
                raise ValueError('original first response changed')
        index[key] = a
    if expected or sum(a['windows'] for k,a in index.items() if k[0]=='all')!=obj['windows']:
        raise ValueError('incomplete summary')
    check_panels(index,parts,COUNTS)
    for (s,p,c,m),a in index.items():
        b = index[s,p,'noisy',m]
        if any(a[k]!=b[k] for k in ('prehistory','early','quiet')):
            raise ValueError('inconsistent prehistory')
    keys = set(product(PROFILES,CASES,METHODS,CLOCKS,LIMITS))
    budgets = {}
    for r in rows(folder/'budgets.csv'):
        key = p,c,m,h,f = (r['profile'],r['case'],r['method'],r['clock'],float(r['limit_s']))
        if key not in keys or r['scope']!='all' or int(r['windows'])!=288:
            raise ValueError('unexpected age gate')
        keys.remove(key)
        a = {k:int(r[k]) for k in BUDGET}
        b = index['all',p,c,m]
        support = b['with_anchor' if h=='age_s' else 'consecutive']
        if (min(a.values())<0 or any(a[k]>b[k] for k in BUDGET)
                or a['raw']!=a['wrong']+a['unknown']+a['checked']
                or not a['signed_2s']<=a['signed']<=min(support,a['checked'])
                or f==0 and a['signed']!=b['current_votes']):
            raise ValueError('incorrect first-response filtering')
        budgets[key] = a
    if keys:
        raise ValueError('incomplete age budget table')
    for (p,c,m,h,f),a in budgets.items():
        if f:
            previous = budgets[p,c,m,h,LIMITS[LIMITS.index(f)-1]]
            if any(previous[k]>a[k] for k in BUDGET):
                raise ValueError('non-nested budgets')
        linked = budgets[p,c,m,'age_s',f]
        if any(a[k]>linked[k] or f==0 and a[k]!=linked[k] for k in BUDGET):
            raise ValueError('inconsistent age clocks')
    return obj['windows']


if __name__=='__main__':
    print('Verified first responses',verify())
