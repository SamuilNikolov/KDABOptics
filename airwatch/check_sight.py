"""Recalculate the analytical denominators and assumption nesting for Sight906."""
from itertools import product
from math import isfinite

from .check_block_camera import partitions,identifier
from .check_archive import METRICS,read,rows,verify_files

PROFILES = ('nominal','quick','middle6','slow','switch','reset_switch')
CASES = ('noisy','delay','east25','north25','up10','mixed','side10','side25','radial150','drift2',
         'side5','side15','side50','side100','side250','side500')
DETAIL = ('noisy','delay','radial150','side25','side50','side100')
RULES = dict(synchronized=(12.,0.),clock=(12.,.25),wide=(24.,.25),wide_synchronized=(24.,0.))
MEASURES = ('present','optical','position','motion','valid','covered','positive','supported','multiple')
FIELDS = ('stations','ready_packets','valid_packets','possible','first','fixed',
          *(k+'_'+m for k,m in product(('first','fixed'),MEASURES)))


def counts(r,n):
    x = {k:int(r[k]) for k in FIELDS}
    if (min(x.values())<0 or x['stations']!=n or x['possible']>n
            or not 3*x['possible']<=x['valid_packets']<=x['ready_packets']<=45*n
            or x['first']!=x['first_positive'] or x['first_valid']>x['possible']
            or x['first_supported']!=x['first_valid']):
        raise ValueError('inconsistent packet counts')
    for k in ('first','fixed'):
        y = {m:x[k+'_'+m] for m in MEASURES}
        if (max(y.values())>x[k] or x[k]>n or y['optical']>y['present']
                or y['valid']>min(y['optical'],y['motion'],y['position'],y['covered'])
                or y['valid']<y['optical']+y['motion']+y['position']-2*x[k]
                or y['supported']>min(y['valid'],y['positive'])
                or y['supported']<y['valid']+y['positive']-x[k]):
            raise ValueError('bad assumption intersection')
        for m in ('low','high','width','target','time'):
            name = k+'_'+m
            lo,hi = r[name+'_p50'],r[name+'_p95']
            if (int(r[name+'_n'])!=y['valid'] or not y['valid'] and (lo or hi)
                    or y['valid'] and (not 0<=float(lo)<=float(hi) or not isfinite(float(hi))
                                       or m=='time' and float(hi)>9.)):
                raise ValueError('invalid conditional statistic')
        if y['valid']:
            for q in ('_p50','_p95'):
                if not float(r[k+'_low'+q])<=float(r[k+'_target'+q])<=float(r[k+'_high'+q]):
                    raise ValueError('conditional target missing')
    return x


def reconcile(data,clips):
    parts = partitions(clips)
    sizes = {k:12*n for part in parts for k,n in part.items()}
    sizes['all'] = 288
    expected = {(s,p,c,k) for s,p,c,k in product(sizes,PROFILES,CASES,RULES) if s=='all' or c in DETAIL}
    index = {}
    for r in data:
        key = r['scope'],r['profile'],r['case'],r['rule']
        if key not in expected:
            raise ValueError('unknown cell')
        expected.remove(key)
        index[key] = counts(r,sizes[key[0]])
    if expected:
        raise ValueError('incomplete archive')
    for (s,p,c,k),x in index.items():
        if s=='all' and c in DETAIL:
            for part in parts:
                if any(sum(index[sc,p,c,k][f] for sc in part)!=x[f] for f in FIELDS):
                    raise ValueError('inconsistent scope total')
        base = index[s,p,'noisy',k]
        if any(x[v]!=base[v] for v in ('ready_packets','fixed','fixed_present','fixed_optical','fixed_multiple')):
            raise ValueError('changed observation support')
        for small in ('clock','wide_synchronized') if k=='wide' else ('synchronized',):
            y = index[s,p,c,small]
            if (x['first']>y['first'] or x['fixed_positive']>y['fixed_positive']
                    or x['possible']<y['possible'] or x['valid_packets']<y['valid_packets']
                    or x['fixed_valid']<y['fixed_valid'] or x['fixed_covered']<y['fixed_covered']):
                raise ValueError('nested limits violated')
    return sum(x['stations'] for key,x in index.items() if key[0]=='all')


def audit(folder):
    verify_files(folder)
    meta = read(folder/'manifest.json')
    plan = meta['plan']
    clips = plan['clips']
    rules = {k:dict(position_m=a,clock_s=b,angle_deg=.12,speed_mps=90.) for k,(a,b) in RULES.items()}
    jobs = [dict(clip=c,seed=i,profile=p) for i,c,p in product(range(12),sorted(clips),PROFILES)]
    if (plan['experiment']!='sight906' or plan['split']!='development' or plan['fixed']!=20
            or meta['jobs']!=1728 or plan['rules']!=rules or plan['tasks']!=identifier(jobs)
            or tuple(plan['cases'])!=CASES or tuple(plan['profiles'])!=PROFILES
            or clips!=read(METRICS/'block_891'/'manifest.json')['plan']['clips']):
        raise ValueError('wrong schedule')
    return reconcile(rows(folder/'summary.csv'),clips)


if __name__=='__main__':
    print('Verified',audit(METRICS/'sight_906'))
