"""Audit calibration isolation, decision denominators and region coverage counts offline."""
from itertools import product
import math

from .check_archive import METRICS,read,rows,verify_files

METHODS = ('nominal','roughness','residual','minimum')
CONDITIONS = ('matched','larger_noise','short_memory','rough_bearing','time_jitter')
CASES = ('noisy','delay','side5','side10','side25','up10','north25','east25','radial150','drift2')


def reconcile(data,stations=160):
    keys = set(product(('calibration','diagnostic'),CONDITIONS,CASES,(0.,.25),METHODS))
    index,thresholds = {},{}
    for r in data:
        key = split,s,c,b,m = r['split'],r['condition'],r['case'],float(r['bound']),r['method']
        if key not in keys:
            raise ValueError('unexpected region comparison')
        keys.remove(key)
        q = float(r['threshold'])
        if not 0.<q<math.inf or thresholds.setdefault((b,m),q)!=q:
            raise ValueError('threshold depends on split, condition or case')
        counts = ('windows','comparisons','violations','low_failures','high_failures','fixed_delay_s_n')
        a = {k:int(r[k]) for k in counts}
        n = a['windows']
        if (n!=stations or min(a.values())<0 or a['comparisons']!=45*n
                or not a['low_failures']+a['high_failures']<=a['violations']<=45*n):
            raise ValueError('bad region accounting')
        for prefix in ('fixed','tuned'):
            covered,hits,quiet,paired = (int(r[prefix+'_'+k]) for k in ('covered','alerts','quiet','paired'))
            if (not 0<=covered<=n or not 0<=hits<=n or not 0<=quiet<=n
                    or not max(0,quiet+hits-n)<=paired<=min(quiet,hits)
                    or c=='noisy' and (paired or quiet+hits!=n)
                    or c in ('noisy','delay','radial150') and hits+covered>n):
                raise ValueError('invalid paired detections')
            if prefix=='fixed' and (not n-covered<=a['violations']<=45*(n-covered)
                                    or paired!=a['fixed_delay_s_n']):
                raise ValueError('wrong violation or time denominator')
            a[prefix+'_covered'] = covered
            a[prefix+'_alerts'] = hits
            a[prefix+'_quiet'] = quiet
        if ((a['tuned_covered']-a['fixed_covered'])*(q-4.)<0
                or (a['fixed_alerts']-a['tuned_alerts'])*(q-4.)<0):
            raise ValueError('invalid calibration ordering')
        for k in ('initial_scale','final_scale','late_scale_m','required','late_lower_m',
                  'late_upper_m','late_error_m','late_truth_m','fixed_delay_s'):
            median,tail = r[k+'_p50'],r[k+'_p95']
            count = int(r[k+'_n'])
            if (k!='fixed_delay_s' and count!=n or not count and (median or tail)
                    or count and not 0<=float(median)<=float(tail)<math.inf
                    or k in ('initial_scale','final_scale') and not 1<=float(median)<=float(tail)<=4
                    or count and k=='fixed_delay_s' and not .2<=float(median)<=float(tail)<9.):
                raise ValueError('incorrect region percentiles')
        if float(r['late_upper_m_p50'])<float(r['late_lower_m_p50']):
            raise ValueError('inverted norm interval')
        index[key] = a
    if keys:
        raise ValueError('incomplete region study')
    for (split,s,c,b,m),a in index.items():
        for prefix in ('fixed','tuned'):
            if a[prefix+'_quiet']!=index[split,s,'noisy',b,m][prefix+'_quiet']:
                raise ValueError('mismatched control')
        for other in [index[split,s,c,0.,m],index[split,s,c,b,'nominal']]:
            if (a['fixed_alerts']>other['fixed_alerts'] or a['fixed_covered']<other['fixed_covered']
                    or a['violations']>other['violations']):
                raise ValueError('wider region lost coverage or added alerts')
    return len(index)*stations


def verify(root=METRICS):
    folder = root/'region_847'
    verify_files(folder)
    manifest = read(folder/'manifest.json')
    p = manifest['plan']
    if (p['experiment']!='region847' or p['split']!='development' or p['repeats']!=8
            or p['calibration']!=list(range(4)) or p['diagnostic']!=list(range(4,8))
            or p['rates']!=[5] or tuple(p['cases'])!=CASES or tuple(p['conditions'])!=CONDITIONS
            or tuple(p['methods'])!=METHODS or p['bounds']!=[0.,.25]
            or p['multiplier']!=4. or p['quantile']!=.95):
        raise ValueError('unexpected region study')
    n = reconcile(rows(folder/'summary.csv'))
    if n!=128000 or manifest['windows']!=n:
        raise ValueError('incomplete analytical region study')
    return n


if __name__=='__main__':
    print('Verified analytical region comparisons',verify())
