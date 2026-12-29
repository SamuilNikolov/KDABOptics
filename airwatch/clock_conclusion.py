"""Verify finished timing blocks, reproduce the frozen prefix and measure paired response."""
import argparse
import csv
from datetime import datetime,timezone
from hashlib import sha256
import json
from pathlib import Path
import shutil

import numpy as np

from . import alignment_run as job
from .alignment_report import rows

ROOT=Path(__file__).resolve().parents[1]/'docs'/'metrics'
SHAPE=(len(job.NAMES),len(job.CASES),len(job.SIZES),3,len(job.METHODS),len(job.FIELDS))
SIZES=np.array(job.SIZES)
SHIFT=SIZES[:,None,None]*np.array([0,1,-1])[:,None]


def validate(data):
    if data.shape!=SHAPE or not np.isfinite(data).all() or not (data[...,0]==1).all():
        raise ValueError('unexpected shape or missing trial')
    present=data[...,1]==1
    if (np.any((data[...,1]!=0)&~present) or data[~present,2:].any() or
            not np.isin(data[...,2],[0,1]).all() or np.any(data[...,9]<0.) or
            np.max(data[...,9])>1.70000001):
        raise ValueError('bad validity counters or timing bounds')
    value=data[...,8]
    error=np.abs(value-SHIFT)
    expected=(error,error**2,error<=10.,abs(value)>=20.,(abs(value)>=20.)&(value*SHIFT>0.))
    for k,v in enumerate(expected,3):
        if not np.allclose(data[...,k],np.where(present,v,0.),atol=0.,rtol=2.e-15):
            raise ValueError('counter inconsistent with signed estimate')


def paired(data):
    """One complete observation requires every method in all three arms."""
    shared=(data[...,1]==1).all(axis=(-1,-2))
    estimates=data[...,8]
    gain=(estimates[...,1,:]-estimates[...,2,:])/(2*SIZES[:,None])
    both=(data[...,1:,:,7]==1).all(axis=-2)
    prefix=both[...,job.METHODS.index('prefix'),None]
    wrong=data[...,2].max(axis=-2)
    ok=shared[...,None]
    return np.stack([ok*np.ones_like(gain),ok*gain,ok*(gain<.5),
                     ok*data[...,0,:,6],ok*data[...,1,:,7],ok*data[...,2,:,7],
                     ok*both,ok*prefix*(~both),ok*both*(~prefix),ok*wrong],axis=-1)


def summarize(total,blocks):
    test=np.isin(job.NAMES,job.base.VIEWS)
    passages=np.array(['_'.join(name.split('_')[-2:]) for name in job.NAMES])
    for part,mask in [('development',~test),('evaluation',test)]:
        labels=np.unique(passages[mask])
        sums=total[mask].sum(axis=0)
        left=[total[mask&(passages!=k)].sum(axis=0) for k in labels]
        for i,case in enumerate(job.CASES):
            for j,magnitude in enumerate(job.SIZES):
                for k,method in enumerate(job.METHODS):
                    n,g,low,false,p,m,both,lost,added,wrong=sums[i,j,k]
                    slopes=[v[i,j,k,1]/v[i,j,k,0] for v in left if v[i,j,k,0]]
                    def rate(x):
                        return round(float(x/n),6) if n else None
                    yield dict(blocks=blocks,partition=part,condition=case,magnitude_m=magnitude,
                        method=method,views=int(mask.sum()),passages=len(labels),
                        draws=int(mask.sum())*blocks,matched=int(n),wrong_any_arm=int(wrong),
                        control_alerts=int(false),plus_hits=int(p),minus_hits=int(m),
                        both_hits=int(both),both_lost_vs_prefix=int(lost),both_added_vs_prefix=int(added),
                        mean_response=rate(g),below_half_response=rate(low),
                        omissions=len(slopes),omit_min=round(float(min(slopes)),6) if slopes else None,
                        omit_max=round(float(max(slopes)),6) if slopes else None)


def check_prefix(total):
    with (ROOT/'flight_clock_100.csv').open(newline='') as f:
        for actual,expected in zip(rows(100,total),csv.DictReader(f),strict=True):
            if {k:str(v) if v is not None else '' for k,v in actual.items()}!=expected:
                raise ValueError('first 100 blocks disagree with public snapshot')


def study(folder):
    spec=json.loads((folder/'study.json').read_text())
    version=sha256(Path(job.__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    if spec['version']!=version or any(spec[k]!=list(v) for k,v in (
        ('views',job.NAMES),('cases',job.CASES),('sizes',job.SIZES),
        ('arms',('control','positive','negative')),('methods',job.METHODS),('fields',job.FIELDS))):
        raise ValueError('different experiment')
    status=json.loads((folder/'progress.json').read_text())
    paths=sorted(folder.glob('block-*.npz'))
    if (status['state']!='deadline' or status['until']!=spec['until'] or
            status['views']!=len(job.NAMES) or status['blocks']!=len(paths) or
            len(paths)<=100 or list(folder.glob('*.part')) or
            datetime.fromisoformat(status['updated'])<datetime.fromisoformat(spec['until'])):
        raise ValueError('need a complete, stopped run at deadline')
    return paths


def collect(paths,stop):
    total=np.zeros(SHAPE)
    joint=np.zeros((*SHAPE[:3],len(job.METHODS),10))
    manifest=sha256()
    for i,path in enumerate(paths):
        if i%50==0:
            stop()
        if path.name!=f'block-{i:06d}.npz':
            raise ValueError('block gap')
        with path.open('rb') as src:
            manifest.update(sha256(src.read()).digest())
            src.seek(0)
            with np.load(src,allow_pickle=False) as saved:
                if saved['index'].item()!=i:
                    raise ValueError('wrong block index')
                data=saved['counts']
        validate(data)
        total+=data
        joint+=paired(data)
        if i==99:
            check_prefix(total)
    return total,joint,manifest.hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--until',required=True,type=datetime.fromisoformat)
    a=p.parse_args()
    if a.until.tzinfo is None or a.out.exists():
        p.error('need UTC offset and a new results directory')
    def stop():
        if (any((d/'STOP').exists() for d in [a.folder,*a.folder.parents[:2]]) or
                datetime.now(timezone.utc)>=a.until or shutil.disk_usage(a.folder).free<17*1024**3):
            raise InterruptedError('stop, deadline or disk reserve')
    stop()
    paths=study(a.folder)
    total,joint,blocks_sha=collect(paths,stop)
    n=len(paths)
    if paths!=study(a.folder):
        raise ValueError('inputs changed')
    stop()
    a.out.mkdir()
    for name,records in [('flight_clock_final',list(rows(n,total))),
                          ('flight_clock_matched',list(summarize(joint,n)))]:
        with (a.out/(name+'.csv')).open('x',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(records[0]),lineterminator='\n')
            w.writeheader()
            w.writerows(records)
    files=[Path(__file__),Path(job.__file__),Path(__file__).with_name('alignment_report.py'),
           ROOT/'flight_clock_100.csv',a.folder/'study.json',a.folder/'progress.json',*a.out.glob('*.csv')]
    with (a.out/'summary.local.json').open('x') as f:
        json.dump(dict(version=1,blocks=n,ordered_block_hashes_sha256=blocks_sha,
            generated=datetime.now(timezone.utc).isoformat(),
            hashes={path.name:sha256(path.read_bytes()).hexdigest() for path in files}),f)
    print('Verified',n,'blocks and frozen prefix,',n*int(np.prod(SHAPE[:3])),'paired draws')


if __name__=='__main__':
    main()
