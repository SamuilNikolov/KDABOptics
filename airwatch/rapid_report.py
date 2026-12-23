"""Rebuild rapid calibration sensitivity and false-response tables from local receipts."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay, recorded_region_report as images
from .rapid_campaign import FIELDS, SOURCES, design, validate
from .recordings import read
from .reserve_protocol import digest, identifier, write_once
from .score import table


def controls(data):
    groups = defaultdict(list)
    for r in data:
        for scope in ('all',r['actor']):
            groups[scope,r['condition'],r['policy']].append(r)
    for (s,c,k),group in sorted(groups.items()):
        totals = {f:sum(r[f] for r in group) for f in FIELDS}
        hours = totals['packets']/18000.
        yield dict(scope=s,condition=c,policy=k,runs=len(group),**totals,
                   any_response=sum(r['episodes']>0 for r in group),
                   episodes_per_hour=round(totals['episodes']/hours,6),
                   clusters_per_hour=round(totals['clusters']/hours,6),
                   measured_fraction=round(totals['measured']/totals['packets'],7),
                   active_fraction=round(totals['active']/totals['measured'],7))


def collect(source, root, folder):
    plan,tasks,refs = design(source,root)
    if plan!=read(folder/'plan.json'):
        raise ValueError('changed rapid calibration trial')
    def check(s,r):
        validate(source,s,r,refs)
    for spec,rows in local_replay.collect(folder,tasks,check):
        if source=='recorded':
            yield from images.pair(spec,rows)
        else:
            for row in rows:
                yield dict(spec,**row)


def publish(source, root, folder, out):
    if out.exists():
        raise FileExistsError(out)
    data = list(collect(source,root,folder))
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        if source=='controls':
            table(dest/'circuits.csv',data)
            summary = controls(data)
        else:
            summary = images.summarize(data)
        table(dest/'summary.csv',list(summary))
        hashes = {}
        for path in sorted(dest.glob('*.csv')):
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
            hashes[path.name] = digest(path)
        write_once(dest/'manifest.json',dict(plan=read(folder/'plan.json'),rows=identifier(data),
                   comparisons=len(data),report=digest(Path(__file__)),
                   images=digest(Path(images.__file__)),lf_tables=hashes))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',choices=SOURCES)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.source,a.root,a.folder,a.publish)
