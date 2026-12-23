"""Standard-library verification of paired analytical station summaries."""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
import math

from .check_archive import METRICS,read,rows,verify_files

N = dict(circuit=320,maneuver=360)
CASES = (('control',0),*product(('lateral','vertical','east','north','oblique','forward'),
         (5,10,15,25,50,100)),('radial',150),('sloped',25),('ramp',1),('ramp',2))
PROFILES = ('nominal','larger','quick','slow','optics','persistent_optics','jitter','combined')
PRIMARY = (('nominal','lateral',25,'prompt_accurate'),('slow','lateral',25,'prompt_accurate'),
           ('slow','control',0,'raw'),('combined','control',0,'raw'))
DETAIL = (('control',0),('lateral',25),('vertical',15),('oblique',25),
          ('forward',100),('radial',150),('sloped',25))
ALPHA = .05/24
COUNTS = ('quiet','early','raw','paired','signed','rolling_signed','prompt','accurate',
          'prompt_accurate','fit','exact','enu5','followed','follow5','contaminated','silent',
          'direction_failed','late','imprecise')
QUANTILES = dict(stations=('fixed_error','fixed_target','right_error','up_error',
                           'right_error_signed','up_error_signed'),
                 signed=('time','target','estimate','first_error','rolling_error','estimate_error'),
                 followed=('follow_time','follow_error','initial_matched'),
                 fit=('enu_error','change_error','onset_delta','altitude_jump_error',
                      'altitude_jump_signed'))


def identifier(obj):
    return sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def inventory(data):
    expected = set()
    for family,axes,reps in [
            ('circuit',[('C172P','DA42','DA62','A320neo','B739'),
                        ('rotation','liftoff','crosswind','downwind','base','final','flare','exit')],8),
            ('maneuver',[('near','medium','far'),('approach','crossing','recede'),('slow','fast')],20)]:
        expected.update((family,'/'.join(c),i) for c in product(*axes) for i in range(reps))
    sizes = Counter()
    for a in data:
        key = f,cell,i = a['family'],a['cell'],int(a['replicate'])
        if key not in expected or int(a['sign'])!=(-1)**i or not 0<=int(a['redraws'])<128:
            raise ValueError('duplicate station, missing sign or invalid draw')
        expected.remove(key)
        x,y,z = float(a['range_m']),float(a['aspect_deg']),float(a['speed_mps'])
        if (not 0.<x<math.inf or not 0<=y<=180. or not 0<=z<math.inf
                or bool(a['station_s'])!=(f=='circuit') or bool(a['ground_range_m'])!=(f=='maneuver')):
            raise ValueError('bad geometry')
        for s in ('range_lt1500' if x<1500 else 'range_1500to2999' if x<3000 else 'range_ge3000',
                  'aspect_nose' if y<45 else 'aspect_side' if y<135 else 'aspect_tail',
                  'speed_lt50' if z<50 else 'speed_ge50'):
            sizes[f,s] += 1
    if expected:
        raise ValueError('missing stations')
    return sizes


def counts(r,n):
    a = {k:int(r[k]) for k in COUNTS}
    yes = r['axis'] not in ('control','radial')
    if (int(r['stations'])!=n or min(a.values())<0 or max(a.values())>n
            or a['quiet']+a['early']>n or not a['prompt_accurate']<=a['accurate']<=a['signed']
            or not a['prompt_accurate']<=a['prompt']<=a['signed']<=a['paired']<=min(a['quiet'],a['raw'])
            or a['rolling_signed']>a['paired']
            or not max(a['exact'],a['enu5'])<=a['fit']<=a['signed']
            or (r['method']=='peak' or r['axis']=='ramp') and a['fit']
            or not a['follow5']<=a['followed']<=a['signed']
            or not yes and (a['paired'] or any(a[k] for k in COUNTS[-5:]))):
        raise ValueError('inconsistent outcome counts')
    if yes:
        expected = (n-a['quiet'],a['quiet']-a['paired'],a['paired']-a['signed'],
                    a['signed']-a['prompt'],a['prompt']-a['prompt_accurate'])
        if tuple(a[k] for k in COUNTS[-5:])!=expected:
            raise ValueError('wrong first failure assignment')
    return a


def quantitative(r):
    for denominator,fields in QUANTILES.items():
        for k in fields:
            lo,hi = r[k+'_p50'],r[k+'_p95']
            if int(r[denominator])==0:
                if lo or hi:
                    raise ValueError('estimated missing measurement')
                continue
            x,y = float(lo),float(hi)
            if (not -math.inf<x<=y<math.inf or not k.endswith('_signed') and x<0
                    or k in ('time','follow_time') and y>=9.):
                raise ValueError('invalid measurement distribution')


def paired(main,details,sizes,methods):
    keys = {(*s,*case) for s,case in product(product(N,PROFILES,(0,200),methods),CASES)}
    index = {}
    for r in main:
        k = f,p,h,m,d,x = (r['family'],r['profile'],int(r['delay_ms']),r['method'],r['axis'],int(r['size']))
        if k not in keys:
            raise ValueError('unknown arm')
        keys.remove(k)
        counts(r,N[f])
        quantitative(r)
        index[k] = r
    if keys:
        raise ValueError('missing arms')
    for (f,p,h,m,d,x),a in index.items():
        b = index[f,p,h,'peak',d,x]
        ref = index[f,p,h,m,'control',0]
        if (a['quiet']!=ref['quiet'] or a['early']!=ref['early']
                or int(ref['quiet'])+int(ref['raw'])>N[f]
                or a['early']!=index[f,p,0,m,d,x]['early']
                or any(a[k+'_'+tag]!=b[k+'_'+tag] for k in QUANTILES['stations'] for tag in ('p50','p95'))):
            raise ValueError('changed paired control, early response or fixed error')
        for name in ('signed','raw','prompt_accurate'):
            new,old = int(a[name]),int(b[name])
            g,l = int(a[name+'_gained']),int(a[name+'_lost'])
            if (not 0<=g<=min(new,N[f]-old) or not 0<=l<=min(old,N[f]-new)
                    or g-l!=new-old or m=='peak' and (g or l)):
                raise ValueError('unpaired gains or losses')
    remaining = {(f,s,p,m,*d) for (f,s),p,m,d in product(sizes,('nominal','combined'),methods,DETAIL)}
    totals = {}
    for r in details:
        k = f,s,p,m,d,x = r['family'],r['scope'],r['profile'],r['method'],r['axis'],int(r['size'])
        if k not in remaining:
            raise ValueError('unknown subgroup')
        remaining.remove(k)
        key = f,p,0,m,d,x
        totals.setdefault((key,s.split('_')[0]),Counter()).update(counts(r,sizes[f,s]))
    if remaining:
        raise ValueError('missing subgroup')
    for (k,axis),group in totals.items():
        if any(int(index[k][name])!=value for name,value in group.items()):
            raise ValueError('subgroups disagree on '+axis)
    return index


def intervals(data,index,methods):
    expected = {(f,*d) for f,d in product(N,PRIMARY)}
    for r in data:
        key = f,p,d,x,v = r['family'],r['profile'],r['axis'],int(r['size']),r['endpoint']
        if key not in expected or (r['reference'],r['candidate'])!=tuple(methods):
            raise ValueError('unexpected primary endpoint')
        expected.remove(key)
        n = N[f]
        a,b = [index[f,p,0,m,d,x] for m in methods]
        if (float(r['alpha'])!=ALPHA or int(r['stations'])!=n or int(r['strata'])!=dict(circuit=80,maneuver=36)[f]
                or r['gained']!=b[v+'_gained'] or r['lost']!=b[v+'_lost']):
            raise ValueError('wrong primary denominator')
        for arm,c in [('candidate',int(b[v])),('reference',int(a[v])),('difference',int(b[v])-int(a[v]))]:
            pair = arm=='difference'
            width = 2 if pair else 1
            distance = width*math.sqrt(math.log(2./ALPHA)/(2*n))
            bounds = (c/n,max(-1. if pair else 0.,c/n-distance),min(1.,c/n+distance))
            vals = tuple(float(r[arm+'_'+k]) for k in ('estimate','low','high'))
            upper = r[arm+'_unseen_upper']
            if (int(r[arm+'_count'])!=c or vals!=bounds or not 0<=float(r[arm+'_se'])<=1
                    or bool(upper)!=(not pair and c in (0,n))
                    or upper and not math.isclose((1.-float(upper))**n,ALPHA,abs_tol=1.e-10)):
                raise ValueError('incorrect primary interval')
    if expected:
        raise ValueError('incomplete primary comparisons')


def verify(root=METRICS):
    folder = root/'pass_878'
    plan = read(root.parent/'PASS_878.json')
    meta = read(folder/'manifest.json')
    verify_files(folder)
    if (plan['experiment']!='pass878' or plan['split']!='prospective'
            or plan['cases']!=[list(c) for c in CASES] or plan['alpha']!=ALPHA
            or plan['primary']!=[list(p) for p in PRIMARY] or plan['detail']!=[list(p) for p in DETAIL]
            or plan['methods'][0]!='peak' or len(set(plan['methods']))!=2 or plan['stations']!=680
            or plan['delays']!=[0,200] or set(plan['profiles'])!=set(PROFILES)
            or identifier(plan)!=meta['plan'] or meta['comparisons']!=892160):
        raise ValueError('different prospective design')
    sizes = inventory(rows(folder/'stations.csv'))
    index = paired(rows(folder/'summary.csv'),rows(folder/'subgroups.csv'),sizes,plan['methods'])
    intervals(rows(folder/'precision.csv'),index,plan['methods'])
    return meta['comparisons']


if __name__=='__main__':
    print('Verified paired station comparisons',verify())
