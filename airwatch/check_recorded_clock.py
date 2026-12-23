"""Independently reconcile recorded clock checks across aircraft, weather and phases."""
from itertools import product

from .check_archive import METRICS
from .check_delivery import archive,check_panels,partitions

CASES = ('noisy','delay','east25','north25','up10','mixed','side10','side25','radial150','drift2')
COVERAGE = ('unavailable','unknown','wrong','rejected','valid')
COUNTS = (*COVERAGE,'windows','clips','warmup','competing','conditional','raw','confirmed','quiet',
          'paired','gained','lost','covers','excludes','full_domain','within_5m','error_m_n')


def reconcile(data,clips,repeats):
    parts = partitions(clips)
    sizes = {k:n for part in parts for k,n in part.items()}
    sizes['all'] = len(clips)
    expected = set(product(sizes,CASES,[4.,6.],[0.,.25]))
    index = {}
    for r in data:
        scope,c,d,b = r['scope'],r['case'],float(r['duration']),float(r['bound'])
        key = (scope,c,d,b)
        if key not in expected:
            raise ValueError('unexpected panel')
        expected.remove(key)
        a = {k:int(r[k]) for k in COUNTS}
        index[key] = a
        n,v,h = a['windows'],a['valid'],a['confirmed']
        if (a['clips']!=sizes[scope] or n!=repeats*sizes[scope] or not all(0<=x<=n for x in a.values())
                or sum(a[k] for k in COVERAGE)!=n or a['warmup']+a['competing']>a['unavailable']
                or a['conditional']>v or h>v or not 0<=a['raw']-h<=a['wrong']+a['unknown']
                or not max(0,h+a['quiet']-n)<=a['paired']<=min(h,a['quiet'])
                or a['gained']>h or a['lost']>n-h):
            raise ValueError('inconsistent clock comparison counts')
        if c=='noisy' and (a['paired'] or a['quiet']!=v-h):
            raise ValueError('incorrect control denominator')
        if (a['excludes']+a['full_domain']>v or a['covers']>v
                or not b and (a['full_domain']!=v or a['gained'] or a['lost'])
                or c in ('mixed','delay') and not b and a['covers']
                or c not in ('mixed','delay') and a['excludes']+a['covers']!=v):
            raise ValueError('impossible timing interval accounting')
        errors = a['conditional'] if c in ('noisy','delay','mixed','east25','north25','up10') else 0
        if a['within_5m']>errors:
            raise ValueError('unverified measurement credited')
        for k,count in [('width_s',v),('decision_s',v),('error_m',errors),('up_error_m',errors)]:
            med,tail = r[k+'_p50'],r[k+'_p95']
            if (int(r[k+'_n'])!=count or not count and (med or tail)
                    or count and not 0<=float(med)<=float(tail)<float('inf')
                    or count and k=='width_s' and float(tail)>2*b
                    or count and k=='decision_s' and not 15.6<=float(med)<=float(tail)<16.):
                raise ValueError('invalid conditional measurement')
    if expected:
        raise ValueError('missing recorded clock arm')
    check_panels(index,parts,COUNTS)
    total = 0
    for (scope,c,d,b),a in index.items():
        base = index[scope,c,d,0.]
        if (a['quiet']!=index[scope,'noisy',d,b]['quiet']
                or a['confirmed']!=base['confirmed']+a['gained']-a['lost']
                or any(a[k]!=base[k] for k in ('unknown','wrong','unavailable','competing','warmup'))):
            raise ValueError('unpaired clocks or changed eligibility')
        if scope=='all':
            total += a['windows']
    return total


def verify(root=METRICS):
    manifest,data = archive(root,'recorded_clock_846')
    plan = manifest['plan']
    if (plan['experiment']!='recorded_clock846' or plan['split']!='development'
            or plan['repeats']!=12 or plan['index']!=73 or plan['durations']!=[4.,6.]
            or plan['bounds']!=[0.,.25] or tuple(plan['cases'])!=CASES):
        raise ValueError('unexpected clock experiment')
    n = reconcile(data,plan['clips'],plan['repeats'])
    if n!=11520 or n!=manifest['windows']:
        raise ValueError('incomplete recorded clock study')
    return n


if __name__=='__main__':
    print('Verified recorded clock windows',verify())
