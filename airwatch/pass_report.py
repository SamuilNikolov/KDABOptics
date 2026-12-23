"""Rebuild all frozen analytical tables, retaining both families independently."""
import argparse
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .pass_panels import panels
from .pass_protocol import require
from .pass_schedule import tasks,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table

TABLES = ('summary','subgroups','precision')


def geometry(spec,r):
    meta = r['geometry']
    return dict(r['path'] or {},family=spec['family'],cell='/'.join(spec['cell']),replicate=spec['replicate'],
                sign=spec['sign'],redraws=r['redraws'],range_m=meta['range_m'],
                height_m=meta['height_above_eye_m'],speed_mps=meta['speed_mps'],
                aspect_deg=meta['aspect_deg'],climb_mps=meta['climb_mps'],
                station_s=meta.get('station_s'))


def collect(folder,plan):
    methods = tuple(plan['methods'])
    schedule = list(tasks())
    stream = local_replay.collect(folder,schedule,lambda s,r:validate(s,r,methods))
    rows = {k:[] for k in ('stations',*TABLES)}
    receipts = []
    for family,group in groupby(stream,key=lambda a:a[0]['family']):
        blocks = list(group)
        receipts.extend(identifier((s,r)) for s,r in blocks)
        rows['stations'].extend(geometry(s,r) for s,r in blocks)
        for k,values in zip(TABLES,panels(blocks,methods),strict=True):
            rows[k].extend(values)
        del blocks
    if len(receipts)!=plan['stations']:
        raise ValueError('missing prospective stations')
    return rows,identifier(receipts)


def publish(folder,out):
    plan = require()
    if out.exists() or read(folder/'plan.json')!=plan:
        raise ValueError('different protocol or existing output')
    rows,tag = collect(folder,plan)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        hashes = {}
        for name,entries in rows.items():
            path = dest/(name+'.csv')
            table(path,entries)
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
            hashes[path.name] = digest(path)
        write_once(dest/'manifest.json',dict(plan=identifier(plan),results=tag,
                   comparisons=sum(r['stations'] for r in rows['summary']),lf_tables=hashes))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.folder,a.publish)
