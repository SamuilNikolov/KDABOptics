"""Reconcile the archived transfer measurements without sensors or numerical libraries."""
from collections import Counter
from itertools import product
from math import isfinite,isclose,hypot
from hashlib import sha256
import json

from .check_archive import read,rows,verify_files,METRICS
from .release_precision import paired,TAIL

PLAN = METRICS.parent/'MOTION_917.json'
BRANCHES = ('jump','level','block')
FAMILIES = ('circuit','maneuver')
METHODS = ('linked','aligned_average','persistent')


def inventory(stations,plan):
    tasks = []
    for r in stations:
        f,i = r['family'],int(r['replicate'])
        cell = r['cell'].split('/')
        sign = int(r['sign'])
        tasks.append(dict(family=f,cell=cell,replicate=i,sign=sign))
        x,y,z = float(r['range_m']),float(r['speed_mps']),float(r['aspect_deg'])
        h = float(r['height_m'])
        if (f not in FAMILIES or sign!=(-1)**i or not 0<=int(r['redraws'])<128
                or not all(map(isfinite,[x,y,z,h])) or x<=0 or y<0 or abs(h)>x or not 0<=z<=180):
            raise ValueError('invalid station')
        if f=='maneuver':
            d,a,b = cell
            lo,hi = dict(near=(900,1400),medium=(1800,2700),far=(3200,5200))[d]
            al,ah = dict(approach=(0,35),crossing=(60,120),recede=(145,180))[a]
            sl,sh = dict(slow=(26,43),fast=(60,82))[b]
            radius = float(r['ground_range_m'])
            if (not lo<=radius<=hi or not 80<=h<=480 or not al<=z<=ah or not sl<=y<=sh
                    or not isclose(hypot(radius,h),x,abs_tol=1.e-7) or r['station_s']
                    or not 16<=float(r['period_s'])<=32 or not 1<=float(r['lateral_mps2'])<=4):
                raise ValueError('off-grid pass')
        elif r['ground_range_m'] or int(r['redraws']) or not isfinite(float(r['station_s'])):
            raise ValueError('bad circuit')
    fingerprint = sha256(json.dumps(tasks,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if (fingerprint!=plan['tasks']
            or Counter(s['family'] for s in tasks)!=dict(circuit=720,maneuver=720)):
        raise ValueError('incomplete or reordered stations')


def index(data):
    result = {}
    for row in data:
        k = (row['family'],row['profile'],int(row['delay_ms']),row['axis'],int(row['size']),row['method'])
        if k in result:
            raise ValueError('duplicate entry')
        result[k] = row
    return result


def contrasts(data,plan):
    by = index(data)
    for p,h,a,b in plan['primary']:
        def total(m,field):
            return sum(int(by[f,p,h,a,b,m][field]) for f in FAMILIES)
        m = METHODS[-1]
        for base in METHODS[:-1]:
            q = paired(total(m,'stations'),total(m,'accurate'),total(base,'accurate'),
                       total(m,base+'_gained'),total(m,base+'_lost'))
            yield dict(profile=p,delay_ms=h,axis=a,size=b,method=m,baseline=base,**q)


def reconcile(data,plan,n=720):
    by = index(data)
    expected = {(f,p,h,a,b,m) for f,p,h,(a,b),m in product(
        FAMILIES,plan['profiles'],plan['delays'],plan['cases'],METHODS)}
    if set(by)!=expected:
        raise ValueError('missing comparison')
    for k,r in by.items():
        f,p,h,a,b,m = k
        def other(method):
            return by[(*k[:-1],method)]
        shared = ('stations','early','quiet','raw','clean_raw',*BRANCHES,'level_accurate')
        counts = {field:int(r[field]) for field in (*shared,'signed','prompt','accurate')}
        if (min(counts.values())<0 or counts['stations']!=n or counts['early']+counts['quiet']>n
                or not counts['accurate']<=counts['prompt']<=counts['signed']<=counts['clean_raw']
                or not counts['clean_raw']<=min(counts['raw'],counts['quiet'])<=max(counts['raw'],counts['quiet'])<=n
                or sum(counts[x] for x in BRANCHES)!=counts['raw']
                or counts['level_accurate']>min(counts['level'],counts['accurate'])
                or counts['accurate']-counts['level_accurate']>counts['jump']+counts['block']
                or a in ('control','radial') and counts['signed']
                or a=='control' and counts['clean_raw']):
            raise ValueError('inconsistent counts')
        if (any(counts[x]!=int(other('linked')[x]) for x in shared)
                or counts['quiet']!=int(by[f,p,h,'control',0,m]['quiet'])
                or counts['early']!=int(by[f,p,0,'control',0,m]['early'])):
            raise ValueError('different decision support')
        for base in METHODS[:-1]:
            y = int(other(base)['accurate'])
            g,l = (int(r[base+'_'+field]) for field in ('gained','lost'))
            x = counts['accurate']
            if (min(g,l)<0 or x-g!=y-l or x-g<counts['level_accurate']
                    or y+g>counts['clean_raw'] or m==base and (g or l)):
                raise ValueError('invalid paired counts')
        for field,limit in (('time',9.),('error',1.1e6)):
            pair = r[field+'_p50'],r[field+'_p95']
            if (int(r[field+'_n'])!=counts['signed']
                    or counts['signed'] and not 0<=float(pair[0])<=float(pair[1])<=limit
                    or not counts['signed'] and any(v not in (None,'') for v in pair)):
                raise ValueError('invalid conditional quantiles')
    return len(by)*n


def audit(folder):
    verify_files(folder)
    plan = read(PLAN)
    info = read(folder/'manifest.json')
    if (info['plan']!=plan or info['jobs']!=1440 or plan['stations']!=1440
            or plan['experiment']!='motion917' or plan['split']!='prospective'
            or plan['methods']!=list(METHODS) or plan['tail']!=TAIL or len(plan['primary'])!=6
            or len(info['rows'])!=64 or set(info['lf_tables'])!={'stations.csv','summary.csv','precision.csv'}):
        raise ValueError('unexpected plan')
    inventory(rows(folder/'stations.csv'),plan)
    data = rows(folder/'summary.csv')
    total = reconcile(data,plan)
    for a,b in zip(contrasts(data,plan),rows(folder/'precision.csv'),strict=True):
        if set(a)!=set(b) or any(not abs(v-float(b[k]))<1.e-12 if isinstance(v,float)
                                 else str(v)!=b[k] for k,v in a.items()):
            raise ValueError('changed simultaneous interval')
    return total


if __name__=='__main__':
    print('Verified',audit(METRICS/'motion_917'))
