"""Rebuild the interruption controls and recorded-image accounting from verified receipts."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay,occlusion_controls as controls,occlusion_recorded as recorded
from .occluded_change import POLICIES
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def control_panels(receipts):
    groups = defaultdict(list)
    for spec,r in receipts:
        for n in (0,1,2):
            entries = r['groups'] if not n else [r['groups'][n-1]]
            data = {k:sum(x[k] for x in entries) for k in ('scheduled','measured','anchors',*POLICIES)}
            for scope in ('all',spec['actor']):
                groups[scope,spec['profile'],n].append(dict(seconds=r['seconds'],**data))
    for (scope,profile,n),rows in sorted(groups.items()):
        counts = {k:sum(x[k] for x in rows) for k in rows[0]}
        yield dict(scope=scope,profile=profile,lost=n,circuits=len(rows),**counts)


def summarize(rows):
    raw = [v for r,v,q in rows if v]
    checked = [v for r,v,q in rows if v and v['quality']=='verified' and q]
    hits = [v for v in checked if v['signed'] and v['covered']]
    out = dict(stations=len(rows),eligible=sum(r['eligible']>0 for r,v,q in rows),
               verified=sum(r['verified']>0 for r,v,q in rows),quiet=sum(q for r,v,q in rows),
               raw=len(raw),wrong=sum(v['quality']=='wrong' for v in raw),
               unknown=sum(v['quality']=='unknown' for v in raw),checked=len(checked),
               signed=len(hits),exact=sum(v['exact'] for v in hits),
               within5=sum(v['error']<=5. for v in hits),
               prompt5=sum(v['error']<=5. and v['time']<=1. for v in hits))
    for k in ('time','error'):
        quantiles(out,k,[v[k] for v in hits])
    return out


def camera_panels(receipts):
    groups = defaultdict(list)
    for spec,r in receipts:
        for method in POLICIES:
            ref = r['noisy']
            policy = ref['policies'][method]
            quiet = bool(ref['verified'] and not policy['early'] and not policy['first'])
            for case,x in r.items():
                for scope in ('all',*spec['clip'].rsplit('_',2)):
                    groups[scope,spec['mask'],case,method].append((x,x['policies'][method]['first'],quiet))
    for (s,p,c,m),rows in sorted(groups.items()):
        yield dict(scope=s,mask=p,case=c,method=m,**summarize(rows))


def publish(mode,source,folder,out):
    if mode=='controls':
        plan,tasks = controls.design()
        panels,validate = control_panels,controls.validate
    elif mode=='recorded':
        plan,tasks = recorded.design(source)
        if any(digest(source/(k+'.json'))!=v for k,v in plan['clips'].items()):
            raise ValueError('changed camera measurements')
        panels,validate = camera_panels,recorded.validate
    else:
        raise ValueError('unknown experiment')
    if out.exists() or plan!=read(folder/'plan.json'):
        raise ValueError('changed protocol or existing archive')
    hashes = []
    def receipts():
        for s,r in local_replay.collect(folder,tasks,validate):
            hashes.append(identifier([s,r]))
            yield s,r
    data = list(panels(receipts()))
    from .check_occlusion import reconcile
    total = reconcile(mode,plan,data)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,data)
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=plan,rows=identifier(hashes),total=total,
                   report=digest(Path(__file__)),lf_tables={path.name:digest(path)}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('controls','recorded'))
    for name in ('source','folder'):
        p.add_argument(name,type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.mode,a.source,a.folder,a.publish)
