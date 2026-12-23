"""Archive the fixed-time velocity screen including abstentions and paired support."""
import argparse
from collections import defaultdict
from math import dist,hypot
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .chord_campaign import design
from .chord_trial import FIXED,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles

LIMIT = 2.


def measures(r):
    y,v = r['expected'],r['value']
    valid = r['status']=='verified'
    amount = hypot(*v) if valid else None
    return dict(status=r['status'],truth=hypot(*y),amount=amount,
                raw=v is not None and hypot(*v)>=LIMIT,
                flag=valid and amount>=LIMIT,quiet=valid and amount<LIMIT,
                error=dist(y,v) if valid and r['method'] in FIXED else None)


def panel(spec,rows):
    data = {(r['position'],r['case'],r['intervals'],r['method']):measures(r) for r in rows}
    for (p,c,n,k),r in data.items():
        control = data[p,'nominal',n,k]
        other = data[p,c,n,{'ray':'rate_ray','span':'rate_span'}.get(k,k)]
        other_control = data[p,'nominal',n,{'ray':'rate_ray','span':'rate_span'}.get(k,k)]
        paired = control['quiet'] and r['flag']
        common = k in ('ray','span') and control['quiet'] and other_control['quiet']
        # Restrict point error comparisons to matched, attributed observations.
        matched = k in ('ray','span') and r['error'] is not None and other['error'] is not None
        yield (p,c,n,k),dict(r,control=control['quiet'],paired=paired,
            detected_accurate=paired and r['error'] is not None and r['error']<=1.,
            common=common,both=common and paired and other['flag'],
            gain=common and paired and not other['flag'],loss=common and not paired and other['flag'],
            matched=r['error'] if matched else None,reference=other['error'] if matched else None,
            clip=spec['clip'])


def aggregate(group):
    out = dict(windows=len(group),clips=len(set(r['clip'] for r in group)))
    for name in ('absent','unknown','wrong','verified'):
        out[name] = sum(r['status']==name for r in group)
    for name in ('raw','flag','control','paired','detected_accurate','common','both','gain','loss'):
        out[name] = sum(r[name] for r in group)
    for f in ('truth','amount','error','matched','reference'):
        quantiles(out,f,[r[f] for r in group if r[f] is not None])
    return out


def summarize(receipts,hashes):
    panels = defaultdict(list)
    for spec,rows in receipts:
        hashes.append(identifier([spec,rows]))
        for key,item in panel(spec,rows):
            for scope in ('all',*spec['clip'].rsplit('_',2)):
                panels[(scope,*key)].append(item)
    for (s,p,c,n,k),group in sorted(panels.items()):
        yield dict(scope=s,position=p,case=c,intervals=n,method=k,**aggregate(group))


def publish(source,folder,out):
    if out.exists():
        raise FileExistsError(out)
    plan,tasks = design(source)
    if plan!=read(folder/'plan.json') or any(digest(source/(k+'.json'))!=v for k,v in plan['clips'].items()):
        raise ValueError('changed camera inputs or velocity comparison')
    hashes = []
    data = list(summarize(local_replay.collect(folder,tasks,validate),hashes))
    from .check_chord import reconcile
    total = reconcile(data,plan)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,data)
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=plan,threshold_mps=LIMIT,rows=identifier(hashes),
                   windows=total,report=digest(Path(__file__)),lf_tables={path.name:digest(path)}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('source','folder'):
        p.add_argument(name,type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.source,a.folder,a.publish)
