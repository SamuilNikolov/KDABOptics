"""Audit the camera transfer study and separate association, timing and precision failures."""
import argparse
from collections import Counter,defaultdict
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from . import gate_camera as study,local_replay
from .check_gate_camera import audit,LOSSES
from .pass_protocol import fingerprint_file
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def score(data,c,a,m):
    clean = data['noisy'][a]
    ctrl = clean['methods'][m]
    row = data[c][a]
    current = row['methods'][m]
    first = current['first']
    ready = bool(row['ready'])
    quiet = bool(clean['ready'] and not ctrl['early'] and ctrl['first'] is None)
    raw = first is not None
    fitted = raw and first['value'] is not None
    known = raw and first['quality']=='verified'
    recent = known and first['count']>=3 and first['age']<=2.
    contested = raw and first['competed']
    provisional = raw and (contested or first['support']!='unique')
    signed = quiet and fitted and known and first['aligned']
    prompt = signed and first['time']<=2.
    accurate = prompt and first['error']<=5.
    out = dict(stations=1,ready=ready,quiet=quiet,early=current['early'],raw=raw,
               fitted=fitted,unknown=raw and first['quality']=='unknown',
               wrong=raw and first['quality']=='wrong',competed=contested,
               provisional=provisional,recent=recent,signed=signed,prompt=prompt,
               accurate=accurate,recent_accurate=accurate and recent,
               competed_accurate=accurate and contested,
               provisional_accurate=accurate and provisional)
    for k in ('jump','level','block'):
        out[k] = raw and ('block' if first['source']=='contrast' else first['source'])==k
    # Mutually exclusive terminal outcomes for the spatial interventions.
    failure = next((k for k,v in zip(LOSSES,(ready,quiet,raw,known,fitted,signed,prompt,accurate),
                                    strict=True) if not v),None) if c not in study.CASES[:3] else None
    out.update({k:failure==k for k in LOSSES})
    stats = None
    if signed:
        x,y = first['value']
        u,v = first['target']
        stats = dict(time=first['time'],error=first['error'],right_abs=abs(x-u),up_abs=abs(y-v),
                     age=first['age'])
    return out,stats


def panels(entries):
    totals = defaultdict(Counter)
    values = defaultdict(list)
    for spec,data in entries:
        for c in study.CASES:
            cells = {(a,m):score(data,c,a,m) for a,m in product(study.ASSOCIATIONS,study.METHODS)}
            for (a,m),(counts,stats) in cells.items():
                for label,reference in [('ordinary',cells['ordinary',m][0]),('linked',cells[a,'linked'][0])]:
                    for k in ('accurate','raw'):
                        counts[k+'_'+label+'_gained'] = counts[k] and not reference[k]
                        counts[k+'_'+label+'_lost'] = reference[k] and not counts[k]
                for scope in ('all',*spec['clip'].rsplit('_',2)):
                    key = scope,spec['profile'],c,a,m
                    totals[key].update(counts)
                    if stats:
                        values[key].append(stats)
    for key,x in sorted(totals.items()):
        sc,p,c,a,m = key
        r = dict(scope=sc,profile=p,case=c,association=a,method=m,**x)
        for k in ('time','error','right_abs','up_abs','age'):
            quantiles(r,k,[v[k] for v in values[key]])
        yield r


def publish(source,folder,out):
    plan,jobs = study.design(source)
    if plan!=read(folder/'plan.json') or out.exists():
        raise ValueError('changed study or existing tables')
    if any(digest(source/(k+'.json'))!=v for k,v in plan['clips'].items()):
        raise ValueError('changed camera data')
    receipts = []
    def entries():
        for s,r in local_replay.collect(folder,jobs,study.validate):
            receipts.append(identifier([s,r]))
            yield s,r
    data = list(panels(entries()))
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,data)
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=plan,rows=identifier(receipts),jobs=len(receipts),
                    report=fingerprint_file(Path(__file__)),lf_tables={path.name:digest(path)}))
        print('Verified',audit(dest))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.source,a.folder,a.publish)
