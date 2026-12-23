"""Check every scheduled runway interval, support audit and nested assumption total."""
from itertools import product
from math import isfinite

from .check_archive import METRICS,verify_files,read,rows
from .check_delivery import partitions
from .check_sight import identifier,PROFILES

CASES = ('noisy','delay','range25','range50','range100','range150','up10','up25','up50',
         'late_range150','late_up25')
WIDTHS = (3,10,25,45)
CHANNELS = ('range','up')
RULES = dict(sync=[12.,0.],clock=[12.,.25],wide=[24.,.25])
COUNTS = ('stations','ready_packets','valid_packets','possible','raw','supported','prompt','wrong_sign',
          'optical_failed','sensor_failed','motion_failed','fixed','fixed_valid','fixed_signed','fixed_supported')


def details(rule,c,w,k):
    return rule=='clock' and w in (3,10,25) and ((c,k) in (('range150','range'),('up25','up')))


def counts(row,n):
    x = {k:int(row[k]) for k in COUNTS}
    a,b = x['raw'],x['supported']
    failures = [x[f+'_failed'] for f in ('sensor','motion','optical')]
    if (min(x.values())<0 or x['stations']!=n or max(x[k] for k in x if not k.endswith('packets'))>n
            or not 3*x['possible']<=x['valid_packets']<=x['ready_packets']<=45*n
            or not x['prompt']<=b<=min(a,x['possible']) or x['wrong_sign']>a-b
            or not max(failures)<=a-b<=sum(failures)
            or not x['fixed_supported']<=min(x['fixed_signed'],x['fixed_valid'])
            or x['fixed_signed']+x['fixed_valid']-x['fixed_supported']>x['fixed']
            or row['case'] in ('noisy','delay') and (b or x['fixed_supported'])
            or row['rule']=='sync' and (row['case']=='delay' or row['case'].startswith('late_'))
               and x['valid_packets']):
        raise ValueError('invalid runway coverage')
    for name,expected in [('time',b),('bound',b),('width',b),('fixed_width',x['fixed_valid'])]:
        lo,hi = row[name+'_p50'],row[name+'_p95']
        if (int(row[name+'_n'])!=expected or not expected and (lo or hi)
                or expected and not (0<=float(lo)<=float(hi) and isfinite(float(hi)))
                or expected and name=='time' and float(hi)>9.):
            raise ValueError('invalid conditional runway quantile')
    return x


def reconcile(data,clips):
    parts = partitions(clips)
    size = {s:n*12 for part in parts for s,n in part.items()}
    size['all'] = 288
    keys = {(s,p,r,c,w,k) for s,p,r,c,w,k in product(size,PROFILES,RULES,CASES,WIDTHS,CHANNELS)
            if s=='all' or details(r,c,w,k)}
    index = {}
    coverage = {}
    for row in data:
        key = s,p,r,c,w,k = (row['scope'],row['profile'],row['rule'],row['case'],
                              int(row['half_width_m']),row['channel'])
        if key not in keys:
            raise ValueError('unexpected runway panel')
        keys.remove(key)
        x = index[key] = counts(row,size[s])
        pair = x['ready_packets'],x['fixed']
        if pair!=coverage.setdefault((s,p,w),pair):
            raise ValueError('different directions for identical exposures')
    if keys:
        raise ValueError('missing runway panels')
    for (s,p,r,c,w,k),x in index.items():
        if s!='all':
            continue
        if details(r,c,w,k):
            for part in parts:
                if any(sum(index[v,p,r,c,w,k][f] for v in part)!=x[f] for f in COUNTS):
                    raise ValueError('inconsistent runway subtotals')
        old = dict(sync='sync',clock='sync',wide='clock')[r]
        earlier = index[s,p,old,c,w,k]
        if (x['valid_packets']<earlier['valid_packets'] or x['possible']<earlier['possible']
                or x['fixed_valid']<earlier['fixed_valid'] or x['raw']>earlier['raw']
                or x['fixed_signed']>earlier['fixed_signed']):
            raise ValueError('non-nested time or noise assumptions')
    return sum(x['stations'] for key,x in index.items() if key[0]=='all')


def audit(folder):
    verify_files(folder)
    prior = METRICS/'sight_906'
    verify_files(prior)
    before = read(prior/'manifest.json')['plan']
    meta = read(folder/'manifest.json')
    p = meta['plan']
    tasks = [dict(clip=c,seed=i,profile=a) for i,c,a in product(range(12),sorted(p['clips']),PROFILES)]
    if (meta['jobs']!=1728 or p['experiment']!='runway911' or p['split']!='development'
            or tuple(p['cases'])!=CASES or tuple(p['widths'])!=WIDTHS or tuple(p['profiles'])!=PROFILES
            or tuple(p['channels'])!=CHANNELS or p['rules']!=RULES or p['clips']!=before['clips']
            or p['tasks']!=identifier(tasks) or p['tasks']!=before['tasks']
            or [p[k] for k in ('angle','speed','vertical','fixed')]!=[.12,90.,15.,20]):
        raise ValueError('unexpected runway design')
    return reconcile(rows(folder/'summary.csv'),p['clips'])


if __name__=='__main__':
    print('Verified',audit(METRICS/'runway_911'))
