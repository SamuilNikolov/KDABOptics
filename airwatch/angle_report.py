"""Publish branch-specific exposure summaries with independently reconciled totals."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .angle_controls import design,validate
from .check_angle import FIELDS,SPLITS,reconcile
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table


def panels(receipts):
    groups = defaultdict(Counter)
    for spec,data in receipts:
        for name,entry in data['methods'].items():
            for i,band in enumerate(SPLITS):
                counts = {k:entry[k][i] if k in entry else data[k][i] for k in FIELDS}
                for scope in ('all',spec['actor']):
                    for d in ('all',band):
                        groups[spec['profile'],spec['mode'],scope,d,name].update(counts)
    for (p,m,a,d,k),s in sorted(groups.items()):
        n = s['packets']
        e = s['eligible']
        starts = s['level']+s['jump']+s['both']
        yield dict(profile=p,mode=m,scope=a,distance=d,method=k,**s,hours=round(n/18000,10),
                   episodes=starts,episodes_per_hour=round(18000*starts/n,10) if n else None,
                   active_fraction=round(s['active']/e,10) if e else None)


def publish(folder,out):
    plan,tasks = design()
    if out.exists() or read(folder/'plan.json')!=plan:
        raise ValueError('changed inputs or existing archive')
    signatures = []
    def entries():
        for s,data in local_replay.collect(folder,tasks,validate):
            signatures.append(identifier([s,data]))
            yield s,data
    result = list(panels(entries()))
    total = reconcile(plan,result)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,result)
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=plan,rows=identifier(signatures),packets=total,
                   report=digest(Path(__file__)),lf_tables={path.name:digest(path)}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.folder,a.publish)
