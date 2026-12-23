"""Rebuild the velocity bias and long optical segment studies using Python alone."""
import argparse
from collections import defaultdict
import gzip
import json
from math import isfinite
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from .epoch_report import episodes,endpoint,read,METRICS,ROOT,digest,table
from .freshness_report import SOURCE

OUT = METRICS/'epoch_followup'
AIRCRAFT = ('C172P','DA42','DA62','A320neo','B739')
SHIFTS = (0,25,-25,50,-50)
NAMES = ('step','positive','checked','strong','guard','optical','image')
CODES = ('airwatch/epoch_bias.py','airwatch/bias_trials.py','airwatch/speed_profile.py',
         'airwatch/speed_trials.py','airwatch/speed_stream.py','docs/BIAS_PLAN.md',
         'docs/SPEED_PLAN.md','docs/AFFINE_PLAN.md')


def output(rows):
    return table(rows,list(rows[0]))


def bias(data):
    tapes = defaultdict(list)
    long = defaultdict(list)
    short = ('cache','async','speed','hidden','rough','burst')
    expected = {(i,n,p) for i in range(640,656) for n in read(SOURCE)['plan']['clips'] for p in short}
    expected.update((i,n,p) for i in range(640,656) for n in (*AIRCRAFT,'level15','level40','level70')
                    for p in ('receiver','rough','speed','unmarked'))
    for line in data.splitlines():
        record = json.loads(line)
        k = seed,name,p = record['seed'],record['path'],record['profile']
        if k not in expected:
            raise ValueError('unexpected replay key')
        expected.remove(k)
        if 'alerts' in record:
            times = record['alerts']
            length = record['duration']
            if length!=(960 if name in ('B739','A320neo') else 600) or set(times)!=set(NAMES[:5]):
                raise ValueError('wrong duration or methods')
            for m,stamps in times.items():
                if stamps!=sorted(stamps) or any(not 0<=t<=length for t in stamps):
                    raise ValueError('nonchronological alarms')
                long[p,m].append((length,episodes(stamps),len(stamps)))
            continue
        first = record['first']
        if set(first)!=set(map(str,SHIFTS)):
            raise ValueError('missing paired shifts')
        for obs in first.values():
            for m,(t,v,e,link) in obs.items():
                if (m not in NAMES or not -8.5<=t<=10.5 or not isfinite(v) or e not in (0,1)
                        or (m in ('image','optical'))==(link=='report')):
                    raise ValueError('invalid endpoint')
        for m in NAMES:
            for s in SHIFTS[1:]:
                tapes[p,s,m].append(endpoint(first[str(s)],first['0'],m,s))
    if expected:
        raise ValueError('incomplete bias recordings')
    a,b = [],[]
    for (p,s,m),values in sorted(tapes.items()):
        row = dict(profile=p,shift=s,method=m,n=len(values))
        for k in ('controls','signed','within5','opposite','early','identity_failed'):
            row[k] = sum(x[k] for x in values)
        for k in ('time','error'):
            ns = [x[k] for x in values if x[k] is not None]
            row[k+'_p50'] = round(median(ns),4) if ns else ''
        a.append(row)
    for (p,m),values in sorted(long.items()):
        length,n,hits = map(sum,zip(*values))
        b.append(dict(profile=p,method=m,hours=round(length/3600.,4),episodes=n,
                      activations=hits,per_hour=round(3600*n/length,5)))
    return output(a),output(b)


def grouped(raw,start):
    # Each speed trial uses exactly five offsets with the same random age.
    expected = {(i,a,p,e,c,t) for i in range(start,start+64)
                for a in AIRCRAFT for p in ('roll','brake','level')
                if p!='level' or a=='A320neo'
                for e in (('broadside',) if p=='level' else ('roof','offset'))
                for c in ('fixed','varying') for t in (12,24,48)}
    blocks = {}
    for line in raw.splitlines():
        r = json.loads(line)
        key = tuple(r[k] for k in ('seed','aircraft','phase','eye','condition','duration'))
        if key not in expected:
            raise ValueError('unknown or repeated speed record')
        lag,block = blocks.setdefault(key,(r['lag_s'],{}))
        if r['shift'] not in SHIFTS or r['shift'] in block or lag!=r['lag_s'] or not .32<=lag<=.55:
            raise ValueError('unpaired condition')
        block[r['shift']] = r['result']
        if len(block)==len(SHIFTS):
            expected.remove(key)
            del blocks[key]
            yield key,block
    if expected:
        raise ValueError('incomplete speed trial')


def speed(raw,start):
    rows = defaultdict(list)
    for (_,aircraft,phase,eye,condition,duration),group in grouped(raw,start):
        for method in (('budget','fixed','drifting') if start else ('budget','fixed')):
            def get(r):
                if not r:
                    return 0,None,None,None
                model = r['drifting_clock'] if method=='drifting' else r
                key = 'full_budget_' if method=='budget' else ''
                sign = model[key+'sign']
                estimate = model['displacement_m'] if method!='budget' else None
                lo,hi = model[key+'interval_m' if key else 'displacement_interval_m']
                if (not isfinite(lo) or not isfinite(hi) or lo>hi or sign not in (-1,0,1)
                        or (sign==1 and lo<=0) or (sign==-1 and hi>=0)
                        or (estimate is not None and not lo-1e-4<=estimate<=hi+1.e-4)):
                    raise ValueError('invalid position interval')
                return sign,estimate,lo,hi
            control = get(group[0])[0]
            for s in SHIFTS[1:]:
                sign,estimate,lo,hi = get(group[s])
                correct = sign*s>0 and not control
                accurate = correct and estimate is not None and abs(estimate-s)<=5.
                for leg in ('all',phase):
                    rows[eye,leg,condition,duration,s,method].append(
                        (bool(control),correct,accurate,sign*s<0,hi-lo if hi is not None else None,
                         hi is not None and lo<=s<=hi))
    stats = []
    for (eye,phase,c,t,s,m),values in sorted(rows.items()):
        ctr,hit,accurate,wrong,width,inside = zip(*values)
        w = [v for v in width if v is not None]
        stats.append(dict(eye=eye,phase=phase,condition=c,duration=t,shift=s,method=m,
                          n=len(values),controls=sum(ctr),signed=sum(hit),opposite=sum(wrong),
                          within5=sum(accurate) if m!='budget' else '',available=len(w),
                          contains_truth=sum(inside),width_p50=round(median(w),4) if w else ''))
    return output(stats)


def rebuild(data):
    a,b = bias(data['bias'])
    return dict(short=a,long=b,speed=speed(data['speed'],0),drift=speed(data['drift'],64))


def audit(folder=OUT):
    meta = read(folder/'manifest.json')
    data = {k:gzip.decompress((folder/(k+'.jsonl.gz')).read_bytes()) for k in ('bias','speed','drift')}
    tables = rebuild(data)
    if (meta['data']!={k:digest(v) for k,v in data.items()}
            or meta['tables']!={k:digest(v) for k,v in tables.items()}
            or any((folder/(k+'.csv')).read_bytes().replace(b'\r\n',b'\n')!=v for k,v in tables.items())):
        raise ValueError('changed comparisons')
    print('Verified record counts',{k:len(v.splitlines()) for k,v in data.items()})


def publish(bias_input,speed_input,drift_input,out):
    if out.exists():
        raise FileExistsError(out)
    data = {k:gzip.decompress(f.read_bytes()) for k,f in zip(('bias','speed','drift'),
                                                            (bias_input,speed_input,drift_input))}
    tables = rebuild(data)
    info = dict(data={k:digest(v) for k,v in data.items()},tables={k:digest(v) for k,v in tables.items()},
                sources={k:digest((ROOT/k).read_bytes().replace(b'\r\n',b'\n')) for k in CODES})
    with TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)/'results'
        folder.mkdir()
        for k,v in data.items():
            (folder/(k+'.jsonl.gz')).write_bytes(gzip.compress(v,compresslevel=6,mtime=0))
        for k,v in tables.items():
            (folder/(k+'.csv')).write_bytes(v)
        (folder/'manifest.json').write_text(json.dumps(info,indent=2,sort_keys=True)+'\n',encoding='utf8')
        audit(folder)
        folder.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--publish',nargs=4,type=Path)
    args = p.parse_args()
    if args.publish:
        publish(*args.publish)
    else:
        audit()
