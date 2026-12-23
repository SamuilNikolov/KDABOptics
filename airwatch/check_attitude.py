"""Verify weather attitude counts and matched comparisons without the source recordings."""
from collections import Counter
from itertools import product

from .check_archive import read,rows,verify_files,METRICS

CONDITIONS = ('nominal','delay','side25','up25')
ACTORS = ('A320neo','B739','C172P','DA42','DA62')
PHASES = ('departure','landing')
WEATHER = ('WX_Heavy','WX_ReserveLight','WX_ReserveSquall')
FAMILIES = ('heading_deg','pitch_deg','roll_deg')
DIAMONDS = ('DA42','DA62')
COUNTS = ('stations','votes','verified_votes','available','early','quiet','raw','history','verified',
          'aligned','paired','signed','prompt','accurate','history_accurate','gained','lost')


def scopes(arm):
    yield 'all'
    for key in ('actor','weather','phase'):
        yield arm[key]
    if arm['actor'] in DIAMONDS:
        yield 'diamonds_'+arm['weather']


def reconcile(data,plan,repeats=12):
    sizes = Counter(k for a in plan['arms'].values() for k in scopes(a))
    expected = {(s,c,k,a,m,v) for s,c,k,m in product(sizes,CONDITIONS,FAMILIES,('level','change'))
                for a in (0.,*plan['shifts'][k]) for v in plan['thresholds'][k]}
    by = {}
    for r in data:
        key = s,c,k,a,m,v = (r['scope'],r['condition'],r['field'],float(r['amount']),
                              r['method'],float(r['threshold']))
        if key not in expected:
            raise ValueError('unexpected arm')
        expected.remove(key)
        x = by[key] = {f:int(r[f]) for f in COUNTS}
        n = x['stations']
        if (n!=sizes[s]*repeats or min(x.values())<0
                or max(v for f,v in x.items() if f not in ('votes','verified_votes'))>n
                or not x['verified']<=x['available']<=x['verified_votes']<=x['votes']<=45*n
                or x['available']==0 and x['verified_votes']
                or x['history']>x['raw'] or x['history_accurate']>min(x['history'],x['accurate'])
                or not x['accurate']<=x['prompt']<=x['signed']<=x['paired']<=x['aligned']<=x['verified']<=x['raw']
                or x['paired']>x['quiet'] or not a and (x['paired'] or x['quiet']+x['raw']>n)
                or m=='level' and x['aligned']!=x['verified']):
            raise ValueError('inconsistent response')
        for field,limit in [('time',9.),('error',180.)]:
            pair = r[field+'_p50'],r[field+'_p95']
            if (int(r[field+'_n'])!=x['signed']
                    or x['signed'] and not 0<=float(pair[0])<=float(pair[1])<=limit
                    or not x['signed'] and any(v not in ('',None) for v in pair)):
                raise ValueError('invalid conditional percentiles')
    if expected:
        raise ValueError('missing comparisons')
    for (s,c,k,a,m,v),x in by.items():
        base = by[s,'nominal',k,a,m,v]
        ctrl = by[s,c,k,0.,m,v]
        g,l = x['gained'],x['lost']
        if (x['early']!=base['early'] or x['early']!=ctrl['early'] or x['quiet']!=ctrl['quiet']
                or x['accurate']-base['accurate']!=g-l or g>x['accurate'] or l>base['accurate']
                or g+base['accurate']>x['stations'] or c=='nominal' and (g or l)):
            raise ValueError('inconsistent control or pairing')
        if s=='all':
            for parts in (ACTORS,PHASES,WEATHER):
                if any(sum(by[label,c,k,a,m,v][f] for label in parts)!=x[f] for f in COUNTS):
                    raise ValueError('strata do not sum to overall results')
            if any(sum(by['diamonds_'+w,c,k,a,m,v][f] for w in WEATHER)!=sum(
                    by[d,c,k,a,m,v][f] for d in DIAMONDS) for f in COUNTS):
                raise ValueError('inconsistent Diamond groups')
    return sum(x['stations'] for k,x in by.items() if k[0]=='all')


def audit(folder):
    verify_files(folder)
    info = read(folder/'manifest.json')
    plan = info['plan']
    expected = {'_'.join((w,p,a)):dict(actor=a,phase=p,weather=w)
                for w,p,a in product(WEATHER,PHASES,ACTORS) if w!='WX_Heavy' or a in DIAMONDS}
    if (set(info['lf_tables'])!={'summary.csv'} or info['jobs']!=288 or len(info['rows'])!=64
            or plan['experiment']!='attitude919' or plan['split']!='development'
            or plan['conditions']!=list(CONDITIONS) or plan['arms']!=expected or set(plan['clips'])!=set(expected)
            or plan['shifts']!=dict(heading_deg=[5,10,20],pitch_deg=[3,6,10],roll_deg=[2,5,10])
            or plan['thresholds']!=dict(heading_deg=[5,10],pitch_deg=[3,5],roll_deg=[2,5])):
        raise ValueError('unexpected archive')
    return reconcile(rows(folder/'summary.csv'),plan)


if __name__=='__main__':
    print('Verified',audit(METRICS/'attitude_919'))
