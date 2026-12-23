"""Reconcile complete and partial transverse coverage independently of the replay software."""
from itertools import product

from .check_archive import METRICS
from .check_delivery import archive,check_panels,partitions

CASES = ('noisy','delay','east25','north25','up10','mixed','side10','side25','radial150','drift2')
METHODS = ('nominal','roughness','residual','minimum')
STATES = ('verified','unknown','wrong','calibrating','warming_up','no_bearing',
          'outside_geometry','invalid_position','late')
SAMPLES = (*STATES,'low_failures','high_failures','uncovered','settled_samples')
WINDOWS = ('windows','clips','eligible','complete','available_covered','fully_covered','settled',
           'early','raw','confirmed','quiet','paired','paired_2s','paired_5s')
LATE = ('late_truth_m','late_lower_m','late_upper_m','late_error_m','late_inflation')


def reconcile(data,clips,repeats,methods=METHODS):
    parts = partitions(clips)
    sizes = {k:n for part in parts for k,n in part.items()}
    sizes['all'] = len(clips)
    expected = set(product(sizes,CASES,methods))
    index = {}
    for r in data:
        key = scope,c,m = (r['scope'],r['case'],r['method'])
        if key not in expected:
            raise ValueError('unexpected interval comparison')
        expected.remove(key)
        a = {k:int(r[k]) for k in WINDOWS+SAMPLES}
        index[key] = a
        n,v,e,f = a['windows'],a['verified'],a['eligible'],a['complete']
        if (n!=sizes[scope]*repeats or a['clips']!=sizes[scope] or min(a.values())<0
                or any(a[k]>n for k in WINDOWS) or sum(a[k] for k in STATES)!=45*n
                or not f<=e or not 45*f+e-f<=v<=45*f+44*(e-f)
                or not a['low_failures']+a['high_failures']<=a['uncovered']<=v
                or not a['fully_covered']<=f or not a['available_covered']<=e
                or not 0<=a['available_covered']-a['fully_covered']<=e-f
                or not e-a['available_covered']<=a['uncovered']<=45*(e-a['available_covered'])):
            raise ValueError('bad interval sample or coverage counts')
        if (not f<=a['settled']<=e or not 20*f+a['settled']-f<=a['settled_samples']<=20*a['settled']
                or a['settled_samples']>v or v-a['settled_samples']>25*e
                or not a['paired_2s']<=a['paired_5s']<=a['paired']<=a['confirmed']<=a['raw']
                or a['confirmed']>e or a['paired']>a['quiet']
                or a['raw']>v+a['unknown']+a['wrong']):
            raise ValueError('bad timing or response counts')
        if c=='noisy' and (a['paired'] or not max(0,e-a['raw']-a['early'])<=a['quiet']<=e-a['confirmed']):
            raise ValueError('unexpected quiet control')
        for k in (*LATE,'delay_s'):
            med,tail = r[k+'_p50'],r[k+'_p95']
            size = a['paired' if k=='delay_s' else 'settled']
            if (int(r[k+'_n'])!=size or not size and (med or tail)
                    or size and not 0<=float(med)<=float(tail)<float('inf')
                    or size and k=='delay_s' and float(tail)>=9.
                    or size and k=='late_inflation' and not 1<=float(med)<=float(tail)<=4):
                raise ValueError('incorrect quantile denominator or value')
        if a['settled'] and (float(r['late_upper_m_p50'])<float(r['late_lower_m_p50'])
                             or c in ('noisy','delay','radial150') and float(r['late_truth_m_p95'])>0.):
            raise ValueError('bad magnitude or negative control')
    if expected:
        raise ValueError('missing region comparisons')
    check_panels(index,parts,WINDOWS+SAMPLES)
    total = 0
    for (scope,c,m),a in index.items():
        nominal = index[scope,c,'nominal']
        control = index[scope,'noisy',m]
        if (a['early']!=control['early'] or a['quiet']!=control['quiet']
                or any(a[k]!=nominal[k] for k in STATES[4:])
                or any(a[k]>nominal[k] for k in ('verified','eligible','complete','raw','uncovered'))
                or m=='nominal' and a['calibrating']):
            raise ValueError('inconsistent scale comparison')
        if scope=='all':
            total += a['windows']
    return total


def verify(root=METRICS):
    manifest,data = archive(root,'recorded_region_848')
    p = manifest['plan']
    if (p['experiment']!='recorded_region848' or p['split']!='development'
            or p['repeats']!=12 or p['bound']!=.25 or p['multiplier']!=4.
            or tuple(p['cases'])!=CASES or tuple(p['methods'])!=METHODS):
        raise ValueError('unexpected region protocol')
    n = reconcile(data,p['clips'],p['repeats'])
    if n!=11520 or manifest['windows']!=n:
        raise ValueError('incomplete region study')
    return n


if __name__=='__main__':
    print('Verified recorded region windows',verify())
