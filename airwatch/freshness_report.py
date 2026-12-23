"""Build or verify matched alert, availability and delay tables using standard Python."""
import argparse
from collections import Counter,defaultdict
import csv
import gzip
from hashlib import sha256
from io import StringIO
from itertools import product
import json
from math import hypot,ceil,isfinite
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from .check_archive import METRICS,read

OUT = METRICS/'freshness_927'
PROFILES = ('local','network','cached','stale','outage','outside','wide')
RATES = (1,2,5,10)
CASES = ('clean','side10','side25','side50','up25','radial150')
METHODS = ('arrival','stamp','guarded','continuous')
COLUMNS = ('clip','seed','profile','hz','case','method','scheduled','delivered','duplicates',
           'released','eligible','early','missing','ambiguous','unlinked','age_explained',
           'first_s','identity','estimate_right','estimate_up','lower_m','upper_m')
SOURCE = METRICS/'cadence_836'/'manifest.json'
ROOT = METRICS.parents[1]
CODE = ('airwatch/freshness.py','airwatch/freshness_trials.py','docs/FRESHNESS_PLAN.md','flight.py')


def digest(data):
    return sha256(data).hexdigest()


def design():
    clips = read(SOURCE)['plan']['clips']
    names = sorted(clips)+[f'cross_{s}_{d}' for s,d in product((15,40,70),(750,2000))]
    return list(product(range(8),names))


def validate(r):
    if set(r)!=set(COLUMNS):
        raise ValueError('unexpected outcome fields')
    n,d,k,a,e,f,m,b,u,g = (int(r[key]) for key in COLUMNS[6:16])
    if not (n==16*int(r['hz']) and 0<=k<=d<=n and 0<=g<=e<=a<=d and f in (0,1)
            and min(m,b,u)>=0 and m+b+u+e<=a):
        raise ValueError('invalid delivery counts')
    if r['first_s']=='':
        if any(r[key]!='' for key in COLUMNS[17:]):
            raise ValueError('missing alarm time')
    else:
        x,y,l,h = [float(r[key]) for key in COLUMNS[18:]]
        if not (0<=float(r['first_s'])<=9. and r['identity'] in ('verified','unknown','wrong')
                and isfinite(h) and 12<=l<=hypot(x,y)+2e-6 and hypot(x,y)<=h+2e-6 and e):
            raise ValueError('invalid first indication')


def endpoint(r,ctrl):
    hit = r['first_s']!=''
    faulty = bool(int(ctrl['early']) or ctrl['first_s']!='')
    ok = (hit and not faulty and not int(r['early']) and r['identity']=='verified'
          and r['case'] not in ('clean','radial150'))
    t = float(r['first_s']) if ok else None
    err = None
    if ok and r['case'].startswith('side'):
        goal = (-1)**int(r['seed'])*int(r['case'][4:])
        err = hypot(float(r['estimate_right'])-goal,float(r['estimate_up']))
    return dict(trials=1,insufficient=int(r['eligible'])<2,early=int(r['early']),raw=hit,
                any_alert=hit or int(r['early']),age_explained=int(r['age_explained'])>0,
                wrong=r['identity']=='wrong',unknown=r['identity']=='unknown',
                control_alert=faulty,verified_pair=ok,by2=ok and t<=2.,by5=ok and t<=5.,
                within5m=err is not None and err<=5.,prompt5m=err is not None and err<=5. and t<=2.,
                **{k:int(r[k]) for k in ('scheduled','delivered','released','duplicates')}),t,err


def group(data):
    # One scene and seed per block, and exactly one outcome in each cell.
    expected = set(product(PROFILES,RATES,CASES,METHODS))
    totals,times,errors = defaultdict(Counter),defaultdict(list),defaultdict(list)
    for seed,name in design():
        block = {}
        delivery = {}
        for _ in range(len(expected)):
            r = next(data,None)
            if not r or r['clip']!=name or int(r['seed'])!=seed:
                raise ValueError('wrong or incomplete recording')
            validate(r)
            k = p,h,c,m = r['profile'],int(r['hz']),r['case'],r['method']
            if k not in expected or k in block:
                raise ValueError('duplicate or unknown comparison')
            block[k] = r
            counts = tuple(r[v] for v in ('scheduled','delivered','duplicates','released'))
            if delivery.setdefault((p,h),counts)!=counts:
                raise ValueError('unpaired arrivals')
        scopes = ['analytic',name.rsplit('_',1)[0]] if name.startswith('cross_') else ['camera',*name.rsplit('_',2)]
        for (p,h,c,m),r in block.items():
            x,t,e = endpoint(r,block[p,h,'clean',m])
            baseline = endpoint(block[p,1,c,m],block[p,1,'clean',m])[0]
            for k in ('verified_pair','by2','any_alert'):
                x[k+'_gained'] = x[k] and not baseline[k]
                x[k+'_lost'] = baseline[k] and not x[k]
            for scope in scopes:
                if scope not in ('camera','analytic') and (m!='continuous' or c not in ('clean','side25')):
                    continue
                key = scope,p,h,c,m
                totals[key].update(x)
                if t is not None:
                    times[key].append(t)
                if e is not None:
                    errors[key].append(e)
    if next(data,None) is not None:
        raise ValueError('extra outcomes')
    for key,x in sorted(totals.items()):
        s,p,h,c,m = key
        for k in ('verified_pair','by2','any_alert'):
            if x[k]-totals[s,p,1,c,m][k]!=x[k+'_gained']-x[k+'_lost']:
                raise ValueError('unpaired change')
        out = dict(scope=s,profile=p,hz=h,case=c,method=m,**x)
        for label,values in (('delay_s',times[key]),('error_m',errors[key])):
            out[label+'_p50'] = round(median(values),4) if values else ''
            out[label+'_p95'] = round(sorted(values)[ceil(.95*len(values))-1],4) if values else ''
        yield out


def table(data,fields):
    buf = StringIO()
    w = csv.DictWriter(buf,fieldnames=fields,lineterminator='\n')
    w.writeheader()
    w.writerows(data)
    return buf.getvalue().encode()


def rebuild(raw):
    data = list(group(csv.DictReader(StringIO(raw.decode()))))
    return table(data,list(data[0]))


def audit(folder=OUT):
    info = read(folder/'manifest.json')
    raw = gzip.decompress((folder/'outcomes.csv.gz').read_bytes())
    summary = (folder/'summary.csv').read_bytes().replace(b'\r\n',b'\n')
    if (info['study']!='freshness927' or info['jobs']!=len(design())
            or info['clips']!=read(SOURCE)['plan']['clips']
            or digest(raw)!=info['raw_sha256'] or digest(summary)!=info['summary_sha256']
            or rebuild(raw)!=summary):
        raise ValueError('changed freshness benchmark')
    return raw.count(b'\n')-1


def publish(source,out):
    if out.exists():
        raise FileExistsError(out)
    inventory = [source/f'{i:04}.json' for i in range(len(design()))]
    if set(source.glob('*.json'))!=set(inventory):
        raise ValueError('expected complete receipt inventory')
    hashes = []
    def outcomes():
        for f in inventory:
            receipt = read(f)
            tag = digest(json.dumps(receipt['rows'],sort_keys=True,separators=(',',':'),allow_nan=False).encode())
            if tag!=receipt['digest']:
                raise ValueError('bad receipt')
            hashes.append(tag)
            yield from receipt['rows']
    raw = table(outcomes(),COLUMNS)
    summary = rebuild(raw)
    info = dict(study='freshness927',split='development',jobs=len(inventory),
                clips=read(SOURCE)['plan']['clips'],raw_sha256=digest(raw),summary_sha256=digest(summary),
                receipts_sha256=digest(''.join(hashes).encode()),
                code={f:digest((ROOT/f).read_bytes().replace(b'\r\n',b'\n')) for f in CODE})
    with TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)/'tables'
        folder.mkdir()
        (folder/'outcomes.csv.gz').write_bytes(gzip.compress(raw,compresslevel=6,mtime=0))
        (folder/'summary.csv').write_bytes(summary)
        (folder/'manifest.json').write_text(json.dumps(info,indent=2,sort_keys=True)+'\n',encoding='utf8')
        print('Verified outcomes',audit(folder))
        folder.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path)
    p.add_argument('--publish',type=Path)
    a = p.parse_args()
    if bool(a.source)!=bool(a.publish):
        p.error('provide both source and new destination')
    if a.source:
        publish(a.source,a.publish)
    else:
        print('Verified outcomes',audit())
