"""Paired results from the causal image-based development replay."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import block_camera as study,local_replay
from .check_block_camera import reconcile
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def score(rows,case,m):
    current = rows[case]
    clean = rows['noisy']
    ctrl = clean['methods'][m]
    event = current['methods'][m]
    a = event['first']
    quiet = clean['ready']>0 and not ctrl['early'] and ctrl['first'] is None
    ok = quiet and a is not None and a['quality']=='verified'
    good = ok and a['aligned']
    accurate = good and a['time']<=2. and a['error']<=5.
    block = a is not None and a['source']=='contrast'
    return dict(ready=current['ready']>0,eligible=current['eligible']>0,quiet=quiet,
                raw=a is not None,unknown=bool(a and a['quality']=='unknown'),
                wrong=bool(a and a['quality']=='wrong'),checked=ok,signed=good,accurate=accurate,
                block=block,block_signed=block and good,block_accurate=block and accurate,
                exact=block and good and case!='drift2' and a['exact'])


def panels(entries):
    counts = defaultdict(Counter)
    measurements = defaultdict(list)
    for s,r in entries:
        for c in study.CASES:
            ref = score(r,c,'angle60')
            for m in study.METHODS:
                a = score(r,c,m)
                x = r[c]['methods'][m]['first']
                for k in ('raw','signed','accurate'):
                    a[k+'_gained'] = a[k] and not ref[k]
                    a[k+'_lost'] = ref[k] and not a[k]
                for scope in ('all',*s['clip'].rsplit('_',2)):
                    key = scope,s['profile'],c,m
                    counts[key].update(dict(stations=1,**a))
                    if a['signed']:
                        measurements[key].append(x)
    for key in sorted(counts):
        sc,p,c,m = key
        row = dict(scope=sc,profile=p,case=c,method=m,**counts[key])
        for field in ('time','error'):
            quantiles(row,field,[a[field] for a in measurements[key]])
        yield row


def publish(source,folder,out):
    plan,tasks = study.design(source)
    if plan!=read(folder/'plan.json') or out.exists():
        raise ValueError('changed plan or existing output')
    if any(digest(source/(clip+'.json'))!=h for clip,h in plan['clips'].items()):
        raise ValueError('changed observations')
    hashes = []
    def receipts():
        for s,r in local_replay.collect(folder,tasks,study.validate):
            hashes.append(identifier([s,r]))
            yield s,r
    data = list(panels(receipts()))
    total = reconcile(plan,data)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,data)
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=plan,rows=identifier(hashes),comparisons=total,
                   report=digest(Path(__file__)),lf_tables={path.name:digest(path)}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.source,a.folder,a.publish)
