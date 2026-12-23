"""Reconcile refitted estimates with previously archived events and measured denominators."""
from collections import Counter,defaultdict
from hashlib import sha256
from itertools import product
from math import isfinite

from .check_archive import METRICS,read,rows,verify_files
from .check_block_camera import PROFILES as CAMERA_PROFILES,CASES as CAMERA_CASES

METHODS = ('original','means','linked','optical','enu')
PROFILES = ('nominal','quick','slow','middle6','combined','switch','optics','jitter')
CASES = (('control',0),('lateral',15),('lateral',25),('lateral',50),('lateral',100),
         ('vertical',10),('vertical',25),('vertical',50),('north',25),('east',25),
         ('forward',100),('sloped',25),('oblique',50),('radial',150),('ramp',2))


def counts(r):
    n,raw,measured,signed,prompt,h = [int(r[k]) for k in
        ('stations','raw','measured','signed','prompt','accurate')]
    if not 0<=h<=prompt<=signed<=measured<=raw<=n:
        raise ValueError('inconsistent first response')
    fields = ['time','error']
    if r['method']!='original':
        c,p,pc,up,ok,ua,t = [int(r[k]) for k in ('covered','positive','positive_covered',
                                'up_positive','up_correct','up_accurate','timing_compatible')]
        if (not max(0,c+p-measured)<=pc<=min(c,p)<=max(c,p)<=measured
                or not 0<=ok<=up<=p or not 0<=ua<=measured or not h<=t<=prompt):
            raise ValueError('invalid conditional coverage')
        fields += ['required','radius','lower','up_error','planar_error','width']
        if r['axis'] not in ('control','radial','ramp','drift2'):
            if not 0<=int(r['exact'])<=measured:
                raise ValueError('invalid split count')
            fields.append('onset_error')
    for name in fields:
        v = [r[name+'_'+suffix] for suffix in ('p50','p95')]
        if not measured:
            if any(z!='' for z in v):
                raise ValueError('empty conditional sample')
        elif not 0.<=float(v[0])<=float(v[1]) or not isfinite(float(v[1])):
            raise ValueError('invalid conditional quantiles')
    if measured and r['method']!='original':
        for k in ('p50','p95'):
            if any(float(r[f+'_'+k])>float(r['error_'+k])+1.e-5
                   for f in ('required','up_error','planar_error')):
                raise ValueError('excess residual')
    return n,raw,measured,h


def reconcile(mode,table,reference):
    analytical = mode=='analytic'
    if analytical:
        keys = set(product(('circuit','maneuver'),('calibration','transfer'),PROFILES,(0,200),CASES,METHODS))
    else:
        keys = {('image','transfer',p,200 if c=='mixed' else 0,(c,0),m)
                for p,c,m in product(CAMERA_PROFILES,CAMERA_CASES[3:],METHODS)}
    seen = {}
    original = defaultdict(Counter)
    for r in table:
        key = f,part,p,ms,c,m = (r['family'],r['part'],r['profile'],int(r['delay_ms']),
                                 (r['axis'],int(r['size'])),r['method'])
        if key not in keys:
            raise ValueError('duplicate or unexpected station group')
        keys.remove(key)
        n,raw,v,h = counts(r)
        if n!={'circuit':160,'maneuver':180,'image':288}[f]:
            raise ValueError('wrong group denominator')
        seen[key] = (raw,v,h,r)
        if m=='original':
            original[f,p,ms,c].update(dict(stations=n,raw=raw,measured=v,accurate=h))
    if keys:
        raise ValueError('missing groups')
    for key,(raw,v,h,r) in seen.items():
        orig,s,b,_ = seen[(*key[:-1],'original')]
        if raw!=orig or v>s or analytical and v!=s or key[-1]!='original' and v!=seen[(*key[:-1],'linked')][1]:
            raise ValueError('inconsistent window availability')
        if key[-1]!='enu':
            g,l = int(r['gained']),int(r['lost'])
            if not (0<=g<=min(h,s-b) and 0<=l<=b and g-l==h-b):
                raise ValueError('invalid paired counts')
    for r in reference:
        if r['method']!='robust45':
            continue
        if analytical:
            key = r['family'],r['profile'],int(r['delay_ms']),(r['axis'],int(r['size']))
        elif r['scope']=='all':
            key = 'image',r['profile'],200 if r['case']=='mixed' else 0,(r['case'],0)
        else:
            continue
        if key in original:
            totals = original.pop(key)
            if (totals['stations']!=int(r['stations']) or totals['accurate']!=int(r['accurate'])
                    or totals['raw']>int(r['raw'])
                    or not analytical and (totals['measured']!=int(r['checked']) or totals['raw']!=int(r['raw']))):
                raise ValueError('earlier alert outcomes changed '+str(key))
    if original:
        raise ValueError('missing earlier comparison')
    return sum(int(r['stations']) for r in table)


def audit(mode,folder):
    verify_files(folder)
    meta = read(folder/'manifest.json')
    original,n,exp = {'analytic':('adaptive_893',680,'refit895'),'images':('block_891',1440,'refit896')}[mode]
    base = METRICS/original
    verify_files(base)
    if (meta['source']!=sha256((base/'manifest.json').read_bytes()).hexdigest()
            or meta['jobs']!=n or meta['plan']['experiment']!=exp or meta['plan']['split']!='development'
            or meta['plan']['policy']!='robust45' or tuple(meta['plan']['methods'])!=METHODS):
        raise ValueError('wrong study origin')
    scales = meta['calibration']
    if (set(scales)!=set(METHODS[1:]) or any(not .95*q['count']<=q['covered']<=q['count']
        or not q['count']>0 or not 0.<q['multiplier']<1.e5 for q in scales.values())):
        raise ValueError('invalid calibration')
    data = rows(folder/'summary.csv')
    if mode=='images':
        if read(METRICS/'refit_895/manifest.json')['calibration']!=scales:
            raise ValueError('changed transfer factors')
    else:
        for m,q in scales.items():
            subs = [r for r in data if r['part']=='calibration' and r['method']==m
                    and r['axis'] not in ('control','radial','ramp')]
            for name,key in [('measured','count'),('covered','covered')]:
                if sum(int(r[name]) for r in subs)!=q[key]:
                    raise ValueError('calibration counts changed')
    return reconcile(mode,data,rows(base/'summary.csv'))


if __name__=='__main__':
    for label,folder in [('analytic','refit_895'),('images','refit_896')]:
        print(label,audit(label,METRICS/folder))
