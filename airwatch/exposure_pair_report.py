"""Compare report-time angular estimates against separate simulator references."""
import argparse
from bisect import bisect_left
from collections import Counter,defaultdict
from itertools import product
from math import ceil, hypot
from pathlib import Path
from tempfile import TemporaryDirectory

from .check_archive import METRICS,read,rows,verify_files
from .exposure_pair import LIMIT,predict

SOURCE = METRICS/'cadence_836'
OUT = METRICS/'exposure_923'
METHODS = ('current','pair','five')
STATUS = ('late','missing','unverified','verified')
FILES = ('errors.csv','summary.csv')


def error_mm(position,eye,v):
    x,y,z = (p-a for p,a in zip(position,eye,strict=True))
    u,v,w = v
    if x*u+y*v+z*w<=0.:
        raise ValueError('target is behind the optical ray')
    return round(1000*hypot(y*w-z*v,z*u-x*w,x*v-y*u))


def evaluate(clip,times,positions):
    frames = clip['optical']
    stamps = [r['t'] for r in frames]
    if any(b<=a for a,b in zip(stamps,stamps[1:])):
        raise ValueError('unordered camera clock')
    predictions = []
    for t in times:
        i = bisect_left(stamps,t)
        if i>=len(frames):
            raise ValueError('expected a full recording')
        predictions.append((i,predict(frames[max(0,i-4):i+1],t)))
    # Only the scoring stage receives identity and truth.
    actor,labels = clip['actor'],clip['targets']
    for t,position,(i,items) in zip(times,positions,predictions,strict=True):
        dt = stamps[i]-t
        row = dict(wait_us=round(1e6*dt),samples=0,status='late' if dt>LIMIT else 'missing')
        if dt<=LIMIT and actor in labels[i]:
            if labels[i].count(actor)!=1:
                raise ValueError('ambiguous truth match')
            item = items[labels[i].index(actor)]
            n = item['samples']
            used = 5 if n==5 else min(2,n)
            history = []
            for j in range(i-used+1,i+1):
                key, = [k for k,o in enumerate(frames[j]['observations']) if o['track']==item['track']]
                history.append(labels[j][key])
            row.update(samples=used,status='unverified' if set(history)!={actor} else 'verified')
            if row['status']=='verified':
                if frames[i]['observations'][labels[i].index(actor)]['eye_enu']!=clip['eye']:
                    raise ValueError('moving camera origin')
                row.update({k:error_mm(position,clip['eye'],item[k]) for k in METHODS})
        yield row


def measurements(source,clips):
    from flight import Fleet
    from .block_camera import measurements as schedule
    from .step_replay import verified_clip
    from .reserve_protocol import digest
    fleet = Fleet()
    for name,h in sorted(clips.items()):
        if digest(source/(name+'.json'))!=h:
            raise ValueError('different optical history')
        clip = verified_clip(source,name)
        for seed in range(12):
            spec = dict(clip=name,seed=seed,profile='nominal')
            _,stamps,positions,*_ = schedule(fleet,clip,spec)
            for index,row in enumerate(evaluate(clip,stamps,positions)):
                yield dict(clip=name,seed=seed,packet=index,**row)


def summarize(data,clips):
    expected = set(product(clips,range(12),range(80)))
    groups = defaultdict(list)
    for r in data:
        name = r['clip']
        key = name,int(r['seed']),int(r['packet'])
        if key not in expected:
            raise ValueError('unexpected packet')
        expected.remove(key)
        n,dt,code = int(r['samples']),int(r['wait_us']),r['status']
        if (code not in STATUS or dt<0 or code=='late' and dt<65000 or code!='late' and dt>65000
                or n not in (0,1,2,5) or bool(n)!=(code in STATUS[2:])):
            raise ValueError('invalid observation')
        if code=='verified':
            x,y,z = (int(r[k]) for k in METHODS)
            if min(x,y,z)<0 or n<5 and z!=y or n<2 and x!=y:
                raise ValueError('inconsistent fallback')
        elif any(r.get(k,'')!='' for k in METHODS):
            raise ValueError('unverified truth')
        weather,phase,actor = name.rsplit('_',2)
        keys = ['all',name,weather,actor,phase]
        if actor in ('DA42','DA62'):
            keys.extend(('diamonds',weather+'_diamonds'))
        for scope in keys:
            groups[scope].append(r)
    if expected:
        raise ValueError('missing packet')
    for scope,samples in sorted(groups.items()):
        counts = Counter(r['status'] for r in samples)
        eligible = [r for r in samples if r['status']=='verified']
        for method in METHODS:
            errors = sorted(int(r[method]) for r in eligible)
            size = len(errors)
            yield dict(scope=scope,method=method,scheduled=len(samples),
                       **{k:counts[k] for k in STATUS},
                       paired=sum(int(r['samples'])>=2 for r in eligible),
                       full=sum(int(r['samples'])==5 for r in eligible),
                       p50_mm=errors[ceil(size*.50)-1] if size else '',
                       p95_mm=errors[ceil(size*.95)-1] if size else '',
                       within_m=sum(x<=1000 for x in errors),
                       gained=sum(int(r[method])<=1000<int(r['current']) for r in eligible),
                       lost=sum(int(r['current'])<=1000<int(r[method]) for r in eligible))


def audit(root=OUT):
    verify_files(root)
    meta = read(root/'manifest.json')
    clips = read(SOURCE/'manifest.json')['plan']['clips']
    if (meta['experiment']!='exposure923' or meta['split']!='development'
            or meta['clips']!=clips or set(meta['lf_tables'])!=set(FILES) or len(clips)!=24):
        raise ValueError('unexpected measurement design')
    data = rows(root/FILES[0])
    if [{k:str(v) for k,v in r.items()} for r in summarize(data,clips)]!=rows(root/FILES[1]):
        raise ValueError('different optical comparison')
    return len(data)


def publish(source,out):
    from .pass_protocol import fingerprint_file
    from .reserve_protocol import PROJECT,digest,write_once
    from .score import table
    if out.exists():
        raise FileExistsError(out)
    clips = read(SOURCE/'manifest.json')['plan']['clips']
    data = list(measurements(source,clips))
    totals = list(summarize(data,clips))
    with TemporaryDirectory(dir=out.parent) as tmp:
        root = Path(tmp)/'tables'
        root.mkdir()
        for name,values in zip(FILES,(data,totals),strict=True):
            path = root/name
            table(path,values)
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        code = ('airwatch/exposure_pair.py','airwatch/exposure_pair_report.py',
                'airwatch/block_camera.py','airwatch/cadence_campaign.py','flight.py')
        write_once(root/'manifest.json',dict(experiment='exposure923',split='development',
                   clips=clips,code={k:fingerprint_file(PROJECT/k) for k in code},
                   lf_tables={f:digest(root/f) for f in FILES}))
        print('Verified opportunities',audit(root))
        root.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path)
    p.add_argument('--publish',type=Path)
    a = p.parse_args()
    if bool(a.publish)!=bool(a.source):
        p.error('use --source and --publish together')
    if a.publish:
        publish(a.source,a.publish)
    else:
        print('Verified opportunities',audit())
