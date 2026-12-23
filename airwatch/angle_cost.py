"""Paired sensitivity, including lost detections and delay, for the added angular floor."""
import argparse
from itertools import groupby,product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from . import angle_sensitivity as study,local_replay
from .check_angle_cost import audit
from .pass_panels import CASES,PROFILES,DELAYS,measure
from .pass_report import geometry
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table


def panels(group):
    family = group[0][0]['family']
    for profile,ms in product(PROFILES,DELAYS):
        block = [r['profiles'][profile][str(ms)] for _,r in group]
        for m in study.ANGLES:
            stats,y = measure(block,m)
            time = np.array([a['methods'][m]['time'] for a in block],float)
            if m=='joint5':
                ref,base = y,time
            changes = {}
            for k in ('signed','prompt_accurate','raw'):
                changes[k+'_gained'] = (y[k]&~ref[k]).sum(axis=0)
                changes[k+'_lost'] = (~y[k]&ref[k]).sum(axis=0)
            changes['later'] = (time>base).sum(axis=0)
            changes['lost_by_2s'] = ((base<=2.)&~(time<=2.)).sum(axis=0)
            for i,(axis,size) in enumerate(CASES):
                yield dict(family=family,profile=profile,delay_ms=ms,axis=axis,size=size,method=m,
                           stations=len(group),**{k:v[i] for k,v in stats.items()},
                           **{k:int(v[i]) for k,v in changes.items()})


def publish(folder,out):
    plan = study.design()
    if out.exists() or read(folder/'plan.json')!=plan:
        raise ValueError('changed protocol or existing archive')
    results,stations,signatures = [],[],[]
    stream = local_replay.collect(folder,list(study.tasks()),study.check)
    for _,part in groupby(stream,key=lambda x:x[0]['family']):
        data = list(part)
        signatures.extend(identifier([s,r]) for s,r in data)
        stations.extend(geometry(s,r) for s,r in data)
        results.extend(panels(data))
        del data
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        hashes = {}
        for k,entries in [('summary',results),('stations',stations)]:
            path = dest/(k+'.csv')
            table(path,entries)
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
            hashes[path.name] = digest(path)
        write_once(dest/'manifest.json',dict(plan=plan,rows=identifier(signatures),
                   comparisons=sum(x['stations'] for x in results),
                   report=digest(Path(__file__)),lf_tables=hashes))
        audit(dest)
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.folder,a.publish)
