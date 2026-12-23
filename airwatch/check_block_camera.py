"""Audit coverage and attribution for block decisions on synthetic images."""
from itertools import product
from math import isfinite

from .check_archive import METRICS,read,rows,verify_files
from .check_delivery import check_panels,partitions
from .check_pass import identifier

PROFILES = ('nominal','quick','middle6','slow','switch')
METHODS = ('angle60','robust45','robust5','robust55')
CASES = ('noisy','delay','radial150','side10','side15','side25','side50','up10','mixed','north25','drift2')
PAIRS = ('raw','signed','accurate')
FIELDS = ('stations','ready','eligible','quiet','raw','unknown','wrong','checked','signed','accurate',
          'block','block_signed','block_accurate','exact','time_n','error_n',
          *(f'{k}_{v}' for k,v in product(PAIRS,('gained','lost'))))


def reconcile(plan,data):
    jobs = [dict(clip=c,seed=i,profile=p) for i,c,p in product(range(12),sorted(plan['clips']),PROFILES)]
    if (plan['experiment']!='block891' or plan['split']!='development' or len(plan['clips'])!=24
            or tuple(plan['methods'])!=METHODS or tuple(plan['profiles'])!=PROFILES
            or tuple(plan['cases'])!=CASES or identifier(jobs)!=plan['tasks']):
        raise ValueError('different image study')
    parts = partitions(plan['clips'])
    sizes = {k:12*n for part in parts for k,n in part.items()}
    sizes['all'] = 288
    expected = set(product(sizes,PROFILES,CASES,METHODS))
    index = {}
    for r in data:
        key = s,p,c,m = r['scope'],r['profile'],r['case'],r['method']
        if key not in expected:
            raise ValueError('unknown arm')
        expected.remove(key)
        a = {k:int(r[k]) for k in FIELDS}
        n = sizes[s]
        if (min(a.values())<0 or max(a.values())>n or a['stations']!=n
                or not a['eligible']<=a['ready']<=n or a['raw']>a['ready']
                or not a['accurate']<=a['signed']<=a['checked']<=a['quiet']
                or a['checked']+a['unknown']+a['wrong']>a['raw']
                or not a['block_accurate']<=a['block_signed']<=a['block']<=min(a['eligible'],a['raw'])
                or a['block_accurate']>a['accurate'] or a['block_signed']>a['signed']
                or a['exact']>a['block_signed'] or c=='drift2' and a['exact']
                or m=='angle60' and a['block'] or c in CASES[:3] and a['signed']):
            raise ValueError('inconsistent attribution or availability')
        for field in ('time','error'):
            lo,hi = r[field+'_p50'],r[field+'_p95']
            if a[field+'_n']!=a['signed']:
                raise ValueError('different quantile denominator')
            if a['signed']:
                if not 0<=float(lo)<=float(hi) or not isfinite(float(hi)) or field=='time' and float(hi)>=9.:
                    raise ValueError('invalid interval')
            elif lo or hi:
                raise ValueError('quantile without support')
        index[key] = a
    if expected:
        raise ValueError('missing arm')
    check_panels(index,parts,FIELDS)
    for (s,p,c,m),a in index.items():
        base = index[s,p,c,'angle60']
        ctrl = index[s,p,'noisy',m]
        if (a['quiet']!=ctrl['quiet'] or a['quiet']+ctrl['raw']>ctrl['ready']
                or a['quiet']>base['quiet'] or a['eligible']!=base['eligible']
                or a['ready']!=base['ready'] or a['raw_lost']):
            raise ValueError('changed paired controls')
        for k in PAIRS:
            g,l = a[k+'_gained'],a[k+'_lost']
            if (g-l!=a[k]-base[k] or g>min(a[k],a['block'],sizes[s]-base[k])
                    or l>min(base[k],sizes[s]-a[k])):
                raise ValueError('incorrect paired change')
    return sum(a['stations'] for k,a in index.items() if k[0]=='all')


def verify(root=METRICS):
    folder = root/'block_891'
    verify_files(folder)
    meta = read(folder/'manifest.json')
    n = reconcile(meta['plan'],rows(folder/'summary.csv'))
    if n!=meta['comparisons'] or n!=63360:
        raise ValueError('incomplete image comparison')
    return n


if __name__=='__main__':
    print('Verified image comparisons',verify())
