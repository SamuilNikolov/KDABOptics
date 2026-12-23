"""Post-hoc paired sensitivity to report age across viewing geometries in Confirm904."""
import argparse
from bisect import bisect_right
from collections import Counter,defaultdict
import csv
from hashlib import sha256
import json
from math import cos,radians,sqrt,isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from . import check_confirmation as base
from .check_archive import METRICS,read,rows,verify_files
from .check_gate import SETTINGS,CASES

SOURCE = METRICS/'confirm_904'
OUT = METRICS/'geometry_921'
CELLS = CASES[1:11]
TIMES = (0,200)
CUTS = (12.5,25.,50.)
BANDS = ('below_12.5','12.5_to_25','25_to_50','at_least_50')
STAGES = ('raw','signed','prompt','accurate')


def signature(data):
    return sha256(json.dumps(data,sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()


def transverse(row):
    """True velocity perpendicular to the ray at the intervention, for scoring only."""
    height,distance,speed,climb,aspect = (float(row[k]) for k in
        ('height_m','range_m','speed_mps','climb_mps','aspect_deg'))
    if (not all(map(isfinite,(height,distance,speed,climb,aspect))) or speed<0. or
            not 0<=aspect<=180. or distance<=0. or abs(height)>distance):
        raise ValueError('invalid sightline geometry')
    z = height/distance
    radial = -cos(radians(aspect))*speed*sqrt(max(0.,1.-z*z))+climb*z
    return sqrt(max(0.,speed*speed+climb*climb-radial*radial))


def grade(r,i):
    t = r['time'][i]
    if t is None:
        return 0
    if r['early'] or r['time'][0] is not None or not r['aligned'][i]:
        return 1
    if t>2.:
        return 2
    return 3 if r['error'][i]>5. else 4


def extract(source,stations,meta):
    plan = read(source/'plan.json')
    if meta['plan']!=plan or len(stations)!=meta['jobs']:
        raise ValueError('expected the confirmed schedule')
    tag = signature(plan)
    hashes = []
    expected = {f'{i:05d}.json' for i in range(len(stations))}
    if expected!={f.name for f in (source/'jobs').glob('*.json')}:
        raise ValueError('different inventory')
    for i,s in enumerate(stations):
        receipt = read(source/'jobs'/f'{i:05d}.json')
        spec = dict(family=s['family'],cell=s['cell'].split('/'),replicate=int(s['replicate']),sign=int(s['sign']))
        record = receipt['rows']
        if receipt['key']!=dict(plan=tag,spec=spec) or receipt['hash']!=signature(record):
            raise ValueError('receipt or station mismatch')
        hashes.append(signature([spec,record]))
        out = dict(station=i,transverse_mps=round(transverse(s),6))
        for profile in SETTINGS:
            pair = record['profiles'][profile]
            for ms in TIMES:
                r = pair[str(ms)][plan['methods'][-1]]
                out[f'{profile}_{ms}'] = ''.join(str(grade(r,CASES.index(cell))) for cell in CELLS)
        yield out
    if signature(hashes)!=meta['rows']:
        raise ValueError('different confirmed measurements')


def aggregate(data,stations,reference):
    """Reconcile every intervention marginal before comparing paired report ages."""
    totals = defaultdict(Counter)
    for i,(row,station) in enumerate(zip(data,stations,strict=True)):
        speed = transverse(station)
        if int(row['station'])!=i or float(row['transverse_mps'])!=round(speed,6):
            raise ValueError('incorrect station or velocity')
        band = BANDS[bisect_right(CUTS,speed)]
        for profile in SETTINGS:
            left,right = (row[f'{profile}_{ms}'] for ms in TIMES)
            if any(code not in '01234' for code in left+right):
                raise ValueError('unknown response')
            for (axis,size),x,y in zip(CELLS,left,right,strict=True):
                key = station['family'],profile,band,axis,size
                totals[key][int(x),int(y)] += 1
    sums = defaultdict(Counter)
    result = []
    for key,by in sorted(totals.items()):
        family,profile,band,axis,size = key
        n = sum(by.values())
        out = dict(family=family,profile=profile,band=band,axis=axis,size=size,stations=n)
        for j,name in enumerate(STAGES,1):
            both = sum(v for (x,y),v in by.items() if x>=j and y>=j)
            gained = sum(v for (x,y),v in by.items() if x<j<=y)
            lost = sum(v for (x,y),v in by.items() if y<j<=x)
            out.update({name+'_0':both+lost,name+'_200':both+gained,
                        name+'_gained':gained,name+'_lost':lost})
        for h in TIMES:
            q = sums[family,profile,h,axis,size]
            q['stations'] += n
            for name in STAGES:
                q[name] += out[f'{name}_{h}']
        result.append(out)
    for r in reference:
        if (r['axis'],int(r['size'])) not in CELLS:
            continue
        k = r['family'],r['profile'],int(r['delay_ms']),r['axis'],int(r['size'])
        c = sums.pop(k,None)
        if not c or any(int(r[f])!=v for f,v in c.items()):
            raise ValueError('unmatched confirmation outcome')
    if sums:
        raise ValueError('missing confirmation summary')
    return result


def inputs():
    base.audit('shifts',SOURCE)
    meta = read(SOURCE/'manifest.json')
    policy = meta['plan']['methods'][-1]
    return (rows(SOURCE/'stations.csv'),[r for r in rows(SOURCE/'summary.csv') if r['method']==policy],meta)


def audit(folder=OUT):
    verify_files(folder)
    stations,reference,meta = inputs()
    info = read(folder/'manifest.json')
    if (info['experiment']!='geometry921' or info['split']!='secondary' or info['source']!=meta['rows']
            or info['policy']!=meta['plan']['methods'][-1] or info['cuts']!=list(CUTS)
            or info['cells']!=list(map(list,CELLS)) or set(info['lf_tables'])!={'paired.csv','summary.csv'}):
        raise ValueError('unexpected analysis')
    data = aggregate(rows(folder/'paired.csv'),stations,reference)
    if [{k:str(v) for k,v in r.items()} for r in data]!=rows(folder/'summary.csv'):
        raise ValueError('different paired outcomes')
    return sum(r['stations'] for r in data)


def publish(source,out):
    if out.exists():
        raise FileExistsError(out)
    stations,reference,meta = inputs()
    data = list(extract(source,stations,meta))
    summary = aggregate(data,stations,reference)
    hashes = {}
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        for name,values in [('paired.csv',data),('summary.csv',summary)]:
            f = dest/name
            with f.open('x',encoding='utf8',newline='') as target:
                writer = csv.DictWriter(target,fieldnames=list(values[0]),lineterminator='\n')
                writer.writeheader()
                writer.writerows(values)
            hashes[name] = sha256(f.read_bytes()).hexdigest()
        code = sha256(Path(__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest()
        manifest = dict(experiment='geometry921',split='secondary',policy=meta['plan']['methods'][-1],
                        source=meta['rows'],code=code,cells=CELLS,cuts=CUTS,lf_tables=hashes)
        with (dest/'manifest.json').open('x',encoding='utf8',newline='\n') as f:
            f.write(json.dumps(manifest,indent=2,sort_keys=True)+'\n')
        print('Verified pairs',audit(dest))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path)
    p.add_argument('--publish',type=Path)
    a = p.parse_args()
    if bool(a.source)!=bool(a.publish):
        p.error('use both --source and --publish for a new archive')
    if a.source:
        publish(a.source,a.publish)
    else:
        print('Verified pairs',audit())
