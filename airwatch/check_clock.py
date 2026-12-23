"""Verify local clock-study phase totals, paired baselines and measurement eligibility."""
from itertools import product

from .check_archive import METRICS,read,rows,verify_files

COUNTS = ('windows','quiet','inconsistent','conditional','alerts','paired','gained','lost',
          'excludes_zero','correct_sign','covers','full_domain','within_5m','error_m_n')
CASES = ('quiet','clock','large_clock','up10','east25','north25','along10','mixed','radial150','drift2')


def reconcile(summary,phase,plan):
    phases = plan['phases']
    if (plan['experiment']!='clock845' or plan['split']!='development' or plan['cases']!=list(CASES)
            or len(set(phases))!=8 or len(set(plan['actors']))!=5 or plan['bounds']!=[0.,.25]
            or plan['sigmas']!=[.5,3.,6.] or plan['durations']!=[6,14,30]):
        raise ValueError('unexpected study plan')
    settings = list(product(plan['sigmas'],CASES,plan['durations'],plan['bounds']))
    by_key = {}
    for table,scopes in ((summary,['all']),(phase,phases)):
        expected = set(product(scopes,settings))
        for r in table:
            scope,case,b = r['scope'],r['case'],float(r['bound'])
            k = (scope,(float(r['sigma']),case,int(r['duration']),b))
            if k not in expected:
                raise ValueError('unexpected panel')
            expected.remove(k)
            counts = {name:int(r[name]) for name in COUNTS}
            n = counts['windows']
            v = n-counts['inconsistent']
            e = counts['error_m_n']
            a = counts['alerts']
            if (n!=plan['repeats']*5*(8 if scope=='all' else 1)
                    or any(not 0<=x<=n for x in counts.values()) or a>v or counts['conditional']>v
                    or not max(0,a+counts['quiet']-n)<=counts['paired']<=min(a,counts['quiet'])
                    or counts['gained']>a or counts['lost']>n-a
                    or not counts['correct_sign']<=counts['excludes_zero']<=v
                    or counts['full_domain']+counts['excludes_zero']>v or counts['covers']>v
                    or counts['within_5m']>e or int(r['up_error_m_n'])!=e
                    or e!=(0 if case in ('radial150','drift2') else counts['conditional'])):
                raise ValueError('inconsistent comparison denominators')
            if case=='quiet' and (counts['quiet']!=v-a or counts['paired']):
                raise ValueError('wrong quiet baseline')
            shifted = case in ('clock','large_clock','mixed')
            if (not b and (counts['gained']+counts['lost'] or counts['full_domain']!=v)
                    or not shifted and (counts['correct_sign'] or counts['covers']+counts['excludes_zero']!=v)
                    or (case=='large_clock' or shifted and not b) and counts['covers']):
                raise ValueError('inconsistent timing domain')
            for name,size in [('width_s',v),('best_error_s',v),('clock_only_error_s',v),
                              ('error_m',e),('up_error_m',e)]:
                median,tail = r[name+'_p50'],r[name+'_p95']
                if (int(r[name+'_n'])!=size or size and not 0<=float(median)<=float(tail)<float('inf')
                        or not size and (median or tail)
                        or size and name=='width_s' and float(tail)>2*b):
                    raise ValueError('invalid conditional quantile')
            by_key[k] = counts
        if expected:
            raise ValueError('missing panel')
    for setting in settings:
        if any(sum(by_key[p,setting][k] for p in phases)!=by_key['all',setting][k] for k in COUNTS):
            raise ValueError('phase totals differ')
        s,case,d,b = setting
        for scope in ['all',*phases]:
            row = by_key[scope,setting]
            if (row['alerts']!=by_key[scope,(s,case,d,0.)]['alerts']+row['gained']-row['lost']
                    or row['quiet']!=by_key[scope,(s,'quiet',d,b)]['quiet']):
                raise ValueError('unpaired controls')
    return sum(int(r['windows']) for r in summary)


def verify(root=METRICS):
    folder = root/'clock_845'
    verify_files(folder)
    manifest = read(folder/'manifest.json')
    n = reconcile(rows(folder/'summary.csv'),rows(folder/'phase.csv'),manifest['plan'])
    if n!=57600 or manifest['windows']!=n:
        raise ValueError('incomplete clock study')
    return n


if __name__=='__main__':
    print('Verified analytical profiles',verify())
