"""Exploratory severe-age clearance paired with an independently checked onset replay."""
import argparse
from datetime import datetime
from pathlib import Path
import time

import numpy as np

from . import motion_pool as pool
from .motion_screen import read


def opposite(scene,name,seed,record):
    case,start,source,selected,truth = record
    if case!='step':
        raise ValueError('require original API-only case')
    _,_,change,age = pool.run.base.parameters(seed,name)
    before = (source['pulse']-scene[2][0]['t']<change)[:,None]
    data = dict(source,point=source['point']-(.65+age)*before*source['velocity'])
    return 'severe_clear',start,data,selected,truth


def generate(folder,cache,original,until):
    run = pool.run
    if pool.STOP>run.BLIND_START:
        raise ValueError('exploration only')
    run.verify(folder)
    fleet = run.base.Fleet()
    severe = original[:,:,pool.CASES.index('severe')]
    expected = (pool.STOP-pool.START,len(run.base.VIEWS),3,pool.MAX_ROWS,1+len(pool.FIELDS))
    if severe.shape!=expected or not np.isfinite(severe).all():
        raise ValueError('bad reference')
    out = np.zeros_like(severe)
    for i,index in enumerate(range(pool.START,pool.STOP)):
        seed,size = run.schedule(index)
        ref = run.load_one(folder/f'{index:06d}.npz',index)
        for j,name in enumerate(run.base.VIEWS):
            if time.time()>=until or run.stopped(folder):
                raise InterruptedError('requested stop')
            scene = run.base.draw(name,seed,cache,fleet)
            records = {}
            for row in run.variants(scene,name,seed):
                if row[0] in ('step','severe'):
                    records[row[0]] = row
                if len(records)==2:
                    break
            prior = pool.collect(scene,name,seed,size,records['severe'],ref[j,run.CASES.index('severe')])
            if not np.array_equal(prior,severe[i,j]):
                raise ValueError('inconsistent onset replay')
            out[i,j] = pool.collect(scene,name,seed,size,opposite(scene,name,seed,records['step']),None)
        if (i+1)%18==0:
            print('Compared through',index,flush=True)
    return out


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('cache',type=Path)
    p.add_argument('archive',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=10800 or a.output.exists():
        p.error('fresh output and timezone-aware deadline within three hours required')
    onset = read(a.archive)
    rows = generate(a.folder,a.cache,onset,a.until.timestamp())
    with a.output.open('xb') as f:
        np.savez_compressed(f,rows=rows,start=pool.START,end=pool.STOP,case='severe_clear',
                            fields=pool.FIELDS,gates=pool.GATES)
