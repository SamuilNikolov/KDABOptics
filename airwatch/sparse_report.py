"""Validate the paired 1 Hz replay inventory and reconstruct every summary row."""
import argparse
from collections import defaultdict
import csv
import gzip
import json
from math import hypot,isfinite,ceil
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from .check_archive import METRICS
from .freshness_report import digest,table,design,ROOT

OUT = METRICS/'sparse_928'
PROFILES = ('fresh','late','outage','jitter','late250','late100','late050','speed_bias',
            'jitter100','outside','wide','wrong100','noisy100','private','one_bad')
CASES = dict(clean=0,side25=0,forward25=25,back25=-25,forward50=50,back50=-50)
METHODS = ('blind','bounded','strict','shared')
CAMERA = ('last','pair','center','radial_model','rolling')
PINS = ('airwatch/sparse_motion.py','airwatch/sparse_trials.py','docs/SPARSE_PLAN.md',
        'airwatch/freshness.py','airwatch/freshness_trials.py','flight.py')


def baseline():
    with gzip.open(METRICS/'freshness_927/outcomes.csv.gz','rt',encoding='utf8') as f:
        return {(int(r['seed']),r['clip'],dict(network='fresh',stale='late')[r['profile']],r['case']):r
                for r in csv.DictReader(f) if r['hz']=='1' and r['profile'] in ('network','stale')
                and r['case'] in ('clean','side25') and r['method']=='continuous'}


def match(row,old,seed):
    if (int(old['early'])!=row['early'] or old['identity']!=row['identity'] or
            old['first_s']!=str(row['first'])):
        raise ValueError('original first alert changed')
    if 'errors' in row:
        err = hypot(float(old['estimate_right'])-(-1)**seed*25,float(old['estimate_up']))
        if abs(err-row['errors'][0])>1e-5:
            raise ValueError('original vector changed')


def validate(row):
    hit = row['first']!=''
    if (row['early'] not in (0,1) or not 0<=row['shared_opportunities']<=row['opportunities']<=10
            or (hit and (row['identity'] not in ('wrong','unknown','verified') or not 0<=row['first']<=9))
            or (not hit and row['identity']!='')):
        raise ValueError('bad optical outcome')
    for m in METHODS:
        if m in row:
            t,x,early,*rest = row[m]
            if not -7<=t<=9 or not isfinite(x) or early not in (0,1) or (t<0 and not early):
                raise ValueError('bad motion outcome')
            if m in ('blind','bounded') and not rest[0]<=x<=rest[1]:
                raise ValueError('invalid timing interval')
    if 'refit' in row and not row['first']<=row['refit'][1]<=row['first']+4.000001:
        raise ValueError('invalid refinement time')


def observations(row,ctrl,truth):
    raw = row['first']!=''
    faulty = bool(ctrl['early'] or ctrl['first']!='')
    verified = raw and not faulty and not row['early'] and row['identity']=='verified'
    opt = dict(clean=faulty,raw=raw,early=row['early'],wrong=row['identity']=='wrong',
               unknown=row['identity']=='unknown',verified_optical=verified)
    if not truth:
        if raw and (len(row['errors'])!=4 or any(not 0<=x<1e6 for x in row['errors'])):
            raise ValueError('missing or invalid camera measurements')
        for j,key in enumerate(CAMERA):
            dt,err,refit = None,None,False
            if verified:
                refit = key=='rolling' and 'refit' in row
                if refit:
                    err,dt = row['refit']
                else:
                    dt,err = row['first'],row['errors'][2 if key=='rolling' else j]
            yield key,dict(opt,correct=verified,updated=refit,
                           gained=verified and err<=5<row['errors'][0],
                           lost=verified and row['errors'][0]<=5<err),dt,err
        return
    yield 'optical',dict(opt,correct=verified),row['first'] if verified else None,None
    for m in METHODS:
        hit = m in row
        good = hit and m not in ctrl and not row[m][2] and truth*row[m][1]>0
        flags = dict(clean=m in ctrl,raw=hit,early=hit and row[m][2],
                     wrong=hit and truth*row[m][1]<0,correct=good,both=verified and good,
                     opportunity=row['shared_opportunities' if m=='shared' else 'opportunities']>0)
        t = row[m][0] if good else None
        err = abs(row[m][1]-truth) if good else None
        yield m,flags,t,err


def summarize(data):
    seen = set()
    old = baseline()
    buckets = defaultdict(list)
    expected = {(seed+offset,name,profile) for seed,name in design()
                for offset in (0,128) for profile in (('fresh','late') if not offset else PROFILES)}
    for line in data.splitlines():
        r = json.loads(line)
        seed,name,p = k = r['seed'],r['clip'],r['profile']
        if k in seen or k not in expected or set(r['results'])!=set(CASES):
            raise ValueError('unexpected or repeated run')
        seen.add(k)
        block = r['results']
        for case,row in block.items():
            validate(row)
            if seed<8 and case in ('clean','side25'):
                match(row,old[seed,name,p,case],seed)
            if case=='clean':
                continue
            for m,flags,t,e in observations(row,block['clean'],CASES[case]):
                if m=='shared' and p in ('late250','late100','late050','speed_bias','jitter100','noisy100'):
                    continue
                group = 'crossing' if name.startswith('cross_') else 'kdab'
                split = 'development' if seed<8 else 'replay'
                buckets[split,group,p,case,m].append((flags,t,e))
    if expected!=seen:
        raise ValueError('missing paired replay')
    stats = []
    for k,entries in sorted(buckets.items()):
        out = dict(zip(('split','group','profile','case','method'),k))
        out['n'] = len(entries)
        for col in ('clean','raw','early','wrong','unknown','opportunity','correct','both','updated','gained','lost'):
            out[col] = sum(int(x[0][col]) for x in entries) if col in entries[0][0] else ''
        for i,label in ((1,'delay_s'),(2,'error_m')):
            numbers = sorted(v[i] for v in entries if v[i] is not None)
            out[label+'_p50'] = round(median(numbers),4) if numbers else ''
            out[label+'_p95'] = round(numbers[ceil(.95*len(numbers))-1],4) if numbers else ''
        out['within5m'] = sum(e is not None and e<=5. for _,_,e in entries) if k[-1]!='optical' else ''
        out['by3s'] = sum(t is not None and t<=3. for _,t,_ in entries)
        stats.append(out)
    return table(stats,list(stats[0]))


def audit(folder=OUT):
    info = json.loads((folder/'manifest.json').read_text(encoding='utf8'))
    raw = gzip.decompress((folder/'observations.jsonl.gz').read_bytes())
    summary = (folder/'summary.csv').read_bytes().replace(b'\r\n',b'\n')
    if (digest(raw)!=info['observations'] or digest(summary)!=info['summary']
            or summarize(raw)!=summary):
        raise ValueError('changed replay or score')
    print('Verified scenarios',len(raw.splitlines())*len(CASES),'summary rows',len(summary.splitlines())-1)


def publish(dev,replay,dest):
    if dest.exists():
        raise FileExistsError(dest)
    raw = b''.join(gzip.decompress(f.read_bytes()) for f in (dev,replay))
    summary = summarize(raw)
    info = dict(observations=digest(raw),summary=digest(summary),
                sources={f:digest((ROOT/f).read_bytes().replace(b'\r\n',b'\n')) for f in PINS})
    with TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)/'archive'
        folder.mkdir()
        (folder/'manifest.json').write_text(json.dumps(info,indent=2,sort_keys=True)+'\n',encoding='utf8')
        (folder/'summary.csv').write_bytes(summary)
        (folder/'observations.jsonl.gz').write_bytes(gzip.compress(raw,mtime=0))
        audit(folder)
        folder.rename(dest)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish',nargs=3,type=Path,metavar=('DEVELOPMENT','REPLAY','DEST'))
    args = parser.parse_args()
    if args.publish:
        publish(*args.publish)
    else:
        audit()
