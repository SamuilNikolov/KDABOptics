"""Reconstruct elapsed-time, episode length and availability metrics from control receipts."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from flight import Fleet
from . import local_replay
from .control_exposure import tasks
from .exposure_campaign import check,require
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table

COUNTS = ('packets','eligible','active','episodes','clusters')


def summarize(blocks):
    grouped = defaultdict(list)
    runs = []
    for s,arms in blocks:
        for m,a in arms.items():
            item = dict(s,method=m,**{k:v for k,v in a.items() if k!='runs'})
            runs.append(item)
            for scope in ('all',s['actor']):
                grouped[scope,s['profile'],s['mode'],m].append(item)
    out = []
    for (scope,p,mode,m),group in sorted(grouped.items()):
        aggregate = {k:sum(a[k] for a in group) for k in COUNTS}
        hours = aggregate['packets']/18000.
        rate = {k+'_per_hour':round(aggregate[k]/hours,6) for k in ('episodes','clusters')}
        out.append(dict(scope=scope,profile=p,mode=mode,method=m,circuits=len(group),
                        hours=round(hours,6),**aggregate,**rate,
                        affected=sum(a['active']>0 for a in group),
                        eligible_fraction=round(aggregate['eligible']/aggregate['packets'],8),
                        active_fraction=round(aggregate['active']/aggregate['eligible'],8),
                        longest=max(a['longest'] for a in group)))
    return runs,out


def publish(folder,out):
    plan = require()
    if out.exists() or read(folder/'plan.json')!=plan:
        raise ValueError('different plan or existing output')
    data = list(local_replay.collect(folder,list(tasks()),check(Fleet(),plan['methods'])))
    circuits,summary = summarize(data)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        hashes = {}
        for name,entries in [('circuits',circuits),('summary',summary)]:
            path = dest/(name+'.csv')
            table(path,entries)
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
            hashes[path.name] = digest(path)
        write_once(dest/'manifest.json',dict(plan=identifier(plan),results=identifier(data),
                   comparisons=len(circuits),lf_tables=hashes))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.folder,a.publish)
