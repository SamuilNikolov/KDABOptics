"""Independent reconciliation of conditional timing-window comparisons and paired outcomes."""
from itertools import product
from math import isfinite

from .check_archive import METRICS,read,rows,verify_files
from .check_sight import CASES as ORIGINAL,PROFILES,partitions,identifier

CASES = (*ORIGINAL,'ahead','up25','up50','delay_side25','ahead_side25')
DETAIL = ('noisy','delay','ahead','radial150','side25','side50','up25','delay_side25','ahead_side25')
METHODS = ('single','nearest','trim2','trim5')
NOISE = (12,18,24)
PAIRED = ('raw','supported','prompt','fixed_supported')
FIELDS = ('stations','ready_packets','valid_packets','possible','raw','supported','prompt',
          'sensor_failed','geometry_failed','fixed','fixed_valid','fixed_positive','fixed_supported',
          *(k+'_'+v for k,v in product(PAIRED,('gained','lost'))))


def counts(row,n):
    x = {k:int(row[k]) for k in FIELDS}
    if (min(x.values())<0 or x['stations']!=n or max(x[k] for k in FIELDS if not k.endswith('packets'))>n
            or not 3*x['possible']<=x['valid_packets']<=x['ready_packets']<=44*n
            or not x['prompt']<=x['supported']<=min(x['possible'],x['raw'])
            or x['raw']*3>x['ready_packets']
            or not max(x['sensor_failed'],x['geometry_failed'])<=x['raw']-x['supported']
               <=x['sensor_failed']+x['geometry_failed']
            or not x['fixed_supported']<=min(x['fixed_valid'],x['fixed_positive'])
            or x['fixed_valid']+x['fixed_positive']-x['fixed_supported']>x['fixed']
            or row['case'] in ('noisy','delay','ahead') and (x['fixed_supported'] or x['supported'])):
        raise ValueError('bad support or conditional result')
    for key,nobs in [('first',x['supported']),('fixed',x['fixed_valid'])]:
        for k in ('time','lower','target','slack'):
            field = key+'_'+k
            lo,hi = row[field+'_p50'],row[field+'_p95']
            if (int(row[field+'_n'])!=nobs or not nobs and (lo or hi)
                    or nobs and (not 0<=float(lo)<=float(hi) or not isfinite(float(hi))
                                 or k=='time' and float(hi)>9.)):
                raise ValueError('invalid supported quantile')
        if nobs:
            for q in ['_p50','_p95']:
                if max(float(row[key+'_'+k+q]) for k in ('lower','slack'))>float(row[key+'_target'+q])+1.e-5:
                    raise ValueError('conditional bound exceeds target')
    return x


def reconcile(data,clips):
    parts = partitions(clips)
    sizes = {k:12*v for part in parts for k,v in part.items()}
    sizes['all'] = 288
    expected = {(s,p,c,b,m) for s,p,c,b,m in product(sizes,PROFILES,CASES,NOISE,METHODS)
                if s=='all' or c in DETAIL}
    index = {}
    for r in data:
        key = r['scope'],r['profile'],r['case'],int(r['tolerance_m']),r['method']
        if key not in expected:
            raise ValueError('unexpected clock window')
        expected.remove(key)
        index[key] = counts(r,sizes[key[0]])
    if expected:
        raise ValueError('incomplete clock study')
    for (s,p,c,b,m),x in index.items():
        n = sizes[s]
        if s=='all' and c in DETAIL:
            for part in parts:
                if any(sum(index[k,p,c,b,m][v] for k in part)!=x[v] for v in FIELDS):
                    raise ValueError('inconsistent image subgroups')
        support = index[s,p,'noisy',12,'single' if m=='single' else 'nearest']
        if any(x[k]!=support[k] for k in ('ready_packets','fixed')):
            raise ValueError('different camera coverage')
        if b>12:
            old = index[s,p,c,b-6,m]
            if (x['raw']>old['raw'] or x['fixed_positive']>old['fixed_positive']
                    or any(x[k]<old[k] for k in ('possible','valid_packets','fixed_valid'))):
                raise ValueError('control nesting failed')
        if m=='trim5' and (x['raw']>index[s,p,c,b,'trim2']['raw']
                           or x['fixed_positive']>index[s,p,c,b,'trim2']['fixed_positive']):
            raise ValueError('unexpected gain from trimming')
        base = index[s,p,c,b,'single']
        for k in PAIRED:
            g,l = x[k+'_gained'],x[k+'_lost']
            if (g-l!=x[k]-base[k] or g>min(x[k],n-base[k]) or l>min(n-x[k],base[k])
                    or m=='single' and (g or l)):
                raise ValueError('inconsistent paired comparison')
    return index


def compare(index,original):
    for r in original:
        if r['scope']!='all' or r['rule'] not in ('wide','clock'):
            continue
        key = 'all',r['profile'],r['case'],24 if r['rule']=='wide' else 12,'single'
        x = index[key]
        if (x['raw']>int(r['first']) or x['supported']>int(r['first_valid'])
                or int(r['first'])-x['raw']<int(r['first_valid'])-x['supported']
                or any(x[k]!=int(r[k]) for k in ('fixed','fixed_valid','fixed_positive','fixed_supported'))):
            raise ValueError('different matched evidence')


def audit(folder):
    ref = METRICS/'sight_906'
    for path in (ref,folder):
        verify_files(path)
    meta = read(folder/'manifest.json')
    plan = meta['plan']
    prev = read(ref/'manifest.json')
    jobs = [dict(clip=c,seed=i,profile=p) for i,c,p in product(range(12),sorted(plan['clips']),PROFILES)]
    if (meta['jobs']!=1728 or plan['experiment']!='window908' or plan['split']!='development'
            or tuple(plan['profiles'])!=PROFILES or tuple(plan['cases'])!=CASES
            or tuple(plan['methods'])!=METHODS or tuple(plan['noise'])!=NOISE
            or [plan[k] for k in ('angle','speed','clock','grid','minimum','fixed')]!=[.12,90.,.25,51,10,20]
            or identifier(jobs)!=plan['tasks'] or meta['reference']!=prev['rows']
            or plan['clips']!=prev['plan']['clips']):
        raise ValueError('unexpected window schedule')
    index = reconcile(rows(folder/'summary.csv'),plan['clips'])
    compare(index,rows(ref/'summary.csv'))
    return sum(x['stations'] for k,x in index.items() if k[0]=='all')


if __name__=='__main__':
    print('Verified',audit(METRICS/'window_908'))
