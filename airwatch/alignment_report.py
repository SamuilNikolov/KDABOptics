"""Summarize complete clock-transfer blocks without changing the running job."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from . import alignment_run as job


def aggregate(folder, limit=None):
    meta = json.loads((folder/'study.json').read_text())
    version = sha256(Path(job.__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    if meta['version'] != version or any(meta[k] != list(v) for k,v in (
        ('views',job.NAMES),('cases',job.CASES),('sizes',job.SIZES),
        ('arms',('control','positive','negative')),('methods',job.METHODS),('fields',job.FIELDS))):
        raise ValueError('incompatible study')
    paths = sorted(folder.glob('block-*.npz'))
    if limit is None:
        limit = len(paths)
    if not 0 < limit <= len(paths):
        raise ValueError('requested blocks unavailable')
    total = np.zeros(tuple(len(meta[k]) for k in ('views','cases','sizes','arms','methods','fields')))
    for i,path in enumerate(paths[:limit]):
        if path.name != f'block-{i:06d}.npz':
            raise ValueError('skipped block')
        with np.load(path, allow_pickle=False) as raw:
            data=raw['counts']
            if (int(raw['index']) != i or data.shape != total.shape or
                not np.isfinite(data).all() or not np.all(data[...,0]==1) or
                not np.isin(data[...,1],[0,1]).all() or
                np.any(data[...,[2,5,6,7]]>data[...,1,None]) or np.any(data[...,7]>data[...,6])):
                raise ValueError('invalid block')
            total+=data
    return limit,total


def rows(blocks,counts):
    test = np.isin(job.NAMES,job.base.VIEWS)
    for part,mask in [('development',~test),('evaluation',test)]:
        by_case = counts[mask].sum(axis=0)
        for i,case in enumerate(job.CASES):
            for j,meters in enumerate(job.SIZES):
                for k,method in enumerate(job.METHODS):
                    for sign,values in zip((0,1,-1),by_case[i,j,:,k],strict=True):
                        total,n,wrong,err,sq,near,flag,right,bias,clock = values
                        def scale(x):
                            return round(float(x/n),6) if n else None
                        yield dict(blocks=blocks,partition=part,condition=case,
                            magnitude_m=meters,shift_m=sign*meters,method=method,
                            trials=int(total),scored=int(n),wrong_track=int(wrong),
                            coverage=round(float(n/total),6),mae_m=scale(err),
                            rmse_m=round(float(np.sqrt(sq/n)),6) if n else None,
                            within_10m=scale(near),alert_rate=scale(flag),
                            signed_hit_rate=scale(right) if sign else None,
                            signed_hits_per_trial=round(float(right/total),6) if sign else None,
                            mean_m=scale(bias),clock_mae_s=scale(clock))


def write(folder,out,limit=None):
    n,counts=aggregate(folder,limit)
    records=list(rows(n,counts))
    with out.open('w',newline='',encoding='utf8') as target:
        writer=csv.DictWriter(target,fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    print(n,'blocks,',len(records),'rows')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('study',type=Path)
    p.add_argument('csv',type=Path)
    p.add_argument('--blocks',type=int)
    args=p.parse_args()
    write(args.study,args.csv,args.blocks)
