"""Reconcile all trials and calibration settings against the saved block study tables."""
from itertools import product
from math import isfinite

from .check_archive import METRICS,read,rows,verify_files
from .check_pass import CASES,N,PROFILES,inventory

TYPES = ('A320neo','B739','DA42','DA62','C172P')
MODES = ('nominal','larger','quick','slow','persistent_optics','combined',
         'delay','both','switch','quick6','middle6','timed_quick6')
RULES = ('plain','timed','robust4','robust45','robust5','robust55')
REF = 'angle60'


def controls(data):
    fields = ('circuits','packets','eligible','affected','peaks','clusters')
    index = {}
    for r in data:
        key = p,a,m = r['profile'],r['scope'],r['method']
        counts = c,n,e,f,h,k = tuple(int(r[col]) for col in fields)
        if (key in index or min(counts)<0 or not f<=k<=h<=e<=n or f>c or bool(f)!=bool(h)
                or any(not abs(float(r[col])-v)<1.e-7 for col,v in [('hours',n/18000),
                    ('peaks_per_hour',h*18000/n),('clusters_per_hour',k*18000/n),('active_fraction',h/e)])):
            raise ValueError('invalid rates or counts')
        index[key] = counts
    if len(data)!=len(MODES)*(1+len(TYPES))*len(RULES):
        raise ValueError('invalid inventory')
    for p,m in product(MODES,RULES):
        totals = []
        for a in TYPES:
            counts = index[p,a,m]
            n = 4800 if a in TYPES[:2] else 3000
            e = n*4//5 if p=='both' else n-15
            if counts[:3]!=(30,30*n,30*e):
                raise ValueError('invalid support')
            totals.append(counts)
        if tuple(map(sum,zip(*totals,strict=True)))!=index[p,'all',m]:
            raise ValueError('wrong fleet margin')
    for p,a in product(MODES,('all',*TYPES)):
        peaks = [index[p,a,k][4] for k in RULES[2:]]
        if sorted(peaks,reverse=True)!=peaks:
            raise ValueError('non-nested thresholds')
    return sum(index[p,'all','plain'][1] for p in MODES)


def compare(r,ref,n):
    names = ('quiet','raw','signed','prompt','accurate','block','block_signed','block_accurate','located','exact')
    v = q,h,s,p,a,b,c,d,i,j = [int(r[k]) for k in names]
    if (int(r['stations'])!=n or min(v)<0 or max(v)>n or not a<=p<=s<=min(q,h)
            or not d<=c<=min(s,b) or d>a or b>h or not j<=i<=c
            or r['method']==REF and b or r['axis']=='ramp' and i
            or r['axis'] in ('control','radial') and s):
        raise ValueError('invalid first-response counts')
    for k in ('raw','signed','accurate'):
        new,old = int(r[k]),int(ref[k])
        g,l = int(r[k+'_gained']),int(r[k+'_lost'])
        if (not 0<=g<=min(n-old,new) or not 0<=l<=min(old,n-new) or new-old!=g-l
                or r['method']==REF and (g or l) or k=='raw' and l or g>b):
            raise ValueError('invalid gains and losses')
    for k,count in [('time',s),('error',s),('block_error',c),('split_error',i)]:
        lo,hi = r[k+'_p50'],r[k+'_p95']
        if not count:
            if lo or hi:
                raise ValueError('unsupported measurement')
        elif not (0<=float(lo)<=float(hi) and isfinite(float(hi))) or k=='time' and float(hi)>=9.:
            raise ValueError('invalid quantiles')


def shifts(data):
    index = {(r['family'],r['profile'],int(r['delay_ms']),r['axis'],int(r['size']),r['method']):r for r in data}
    if len(index)!=len(data) or len(data)!=len(N)*len(PROFILES)*2*len(CASES)*(1+len(RULES)):
        raise ValueError('incorrect sensitivity inventory')
    for f,p,h,(axis,size),m in product(N,PROFILES,(0,200),CASES,(REF,*RULES)):
        r = index[f,p,h,axis,size,m]
        ref = index[f,p,h,axis,size,REF]
        ctrl = index[f,p,h,'control',0,m]
        if (r['quiet']!=ctrl['quiet'] or int(r['quiet'])>int(ref['quiet'])
                or int(ctrl['quiet'])+int(ctrl['raw'])>N[f]):
            raise ValueError('inconsistent unchanged controls')
        compare(r,ref,N[f])
    return sum(int(r['stations']) for r in data)


def audit(mode,folder):
    verify_files(folder)
    meta = read(folder/'manifest.json')
    plan = meta['plan']
    exp,jobs = dict(controls=('block889',1800),shifts=('block890',680))[mode]
    if (plan['experiment']!=exp or plan['split']!='development' or meta['jobs']!=jobs
            or set(plan['methods'])!=set(RULES)):
        raise ValueError('different experiment')
    data = rows(folder/'summary.csv')
    if mode=='controls':
        return controls(data)
    inventory(rows(folder/'stations.csv'))
    return shifts(data)


if __name__=='__main__':
    for label,name in [('controls','block_889'),('shifts','block_890')]:
        print(label,audit(label,METRICS/name))
