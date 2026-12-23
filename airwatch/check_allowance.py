"""Check grouped coverage, weather totals and propagation of the calibration settings."""
from collections import Counter,defaultdict
from hashlib import sha256
from math import isfinite

from .check_archive import METRICS,read,rows,verify_files

FITS = ('linked','optical','enu')
RULES = ('constant','floor','quadrature','pooled','worst')
WX = ('WX_Heavy','WX_ReserveLight','WX_ReserveSquall')
COUNTS = ('measured','covered','positive','positive_covered','vertical_exclusion')


def reconcile(data,refs,params):
    expected = Counter()
    for r in refs:
        if (r['method'] not in FITS or r['axis'] in ('control','radial','ramp','drift2')
                or not int(r['measured'])):
            continue
        scope = 'image' if r['family']=='image' else 'analytic'
        k = scope,r['part'],r['profile'],str(r['delay_ms']),r['axis'],int(r['size']),r['method']
        expected[k] += int(r['measured'])
    index = {}
    totals = defaultdict(Counter)
    weather = defaultdict(Counter)
    arms = defaultdict(set)
    calibration = defaultdict(Counter)
    for r in data:
        key = scope,part,p,h,d,z,m,b = (r['scope'],r['part'],r['profile'],r['delay_ms'],r['axis'],
                                      int(r['size']),r['method'],r['shape'])
        if (key in index or b not in RULES or scope not in (*WX,'image','analytic') or m not in FITS
                or (d=='all')!=(h=='all') or d=='all' and z!=0):
            raise ValueError('unexpected row')
        x = {k:int(r[k]) for k in COUNTS}
        n,c,a,ca,u = (x[k] for k in COUNTS)
        if (n<=0 or not max(0,c+a-n)<=ca<=min(c,a)<=max(c,a)<=n or not 0<=u<=a
                or any(not isfinite(float(r[k])) or float(r[k])<0.
                       for k in ('mean_radius_m','median_radius_m','median_lower_m'))):
            raise ValueError('invalid interval counts')
        index[key] = x
        arms[key[:-1]].add(b)
        if d!='all':
            totals[scope,part,p,'all','all',0,m,b].update(x)
        if scope in WX:
            weather[('image',*key[1:])].update(x)
        if part=='calibration' and d=='all':
            if scope!='analytic' or b!='pooled' and c<.95*n:
                raise ValueError('failed profile calibration')
            calibration[m,b].update(x)
    if not data or any(v!=set(RULES) for v in arms.values()):
        raise ValueError('incomplete rule comparisons')
    if {k[:-1] for k in index if k[0] in ('analytic','image') and k[4]!='all'}!=set(expected):
        raise ValueError('different study cases')
    for k,x in index.items():
        scope,part,p,h,d,z,m,b = k
        if (x['measured']!=index[(*k[:-1],'pooled')]['measured']
                or d=='all' and x!=totals[k] or scope=='image' and x!=weather[k]
                or d!='all' and scope not in WX and x['measured']!=expected[k[:-1]]):
            raise ValueError('denominator or subgroup mismatch')
    if (set(totals)!={k for k in index if k[4]=='all'} or set(weather)!={k for k in index if k[0]=='image'}):
        raise ValueError('missing marginal totals')
    for m in FITS:
        for b in RULES:
            r = params[m][b]
            a = calibration[m,b]
            if (a['measured']!=r['count'] or a['covered']!=r['covered']
                    or not 0.<=r['b']<1.e5 or not 0.<=r['k']<1.e5
                    or b in ('floor','quadrature') and r['mean_radius']>params[m]['worst']['mean_radius']+1.e-7):
                raise ValueError('different calibration')
    return sum(expected.values())


def audit(folder):
    meta = read(folder/'manifest.json')
    verify_files(folder)
    ref = []
    for source in ('refit_895','refit_896'):
        base = METRICS/source
        verify_files(base)
        if sha256((base/'manifest.json').read_bytes()).hexdigest()!=meta['sources'][source]:
            raise ValueError('changed source archive')
        ref.extend(rows(base/'summary.csv'))
    return reconcile(rows(folder/'summary.csv'),ref,meta['params'])


if __name__=='__main__':
    print('Verified',audit(METRICS/'allowance_899'))
