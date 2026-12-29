"""Time parallel spatial peak searches on the same complete sequences."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from itertools import permutations
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from .frozen_pairs import create
from .peak_capture import stream
from .peak_track import MODES, follow
from .rear_contrast_study import read
from .rear_match import SPANS, template
from .rear_peaks import distinct, peaks
from .rear_review import SEED, SCHEDULE, images

ORDERS=tuple(permutations((1,2,3)))
DDL="""
CREATE TABLE frames(source TEXT,frame INTEGER,t_s REAL,block INTEGER,ordinal INTEGER,workers INTEGER,
 search_ms REAL,score_delta REAL,PRIMARY KEY(source,frame,block,workers)) WITHOUT ROWID;
CREATE TABLE choices(source TEXT,frame INTEGER,block INTEGER,workers INTEGER,mode TEXT,
 rank INTEGER,reason TEXT,prior_rank INTEGER,prior_reason TEXT,
 PRIMARY KEY(source,frame,block,workers,mode),
 FOREIGN KEY(source,frame,block,workers) REFERENCES frames) WITHOUT ROWID;
CREATE TABLE changes(source TEXT,frame INTEGER,block INTEGER,workers INTEGER,rank INTEGER,
 x1 REAL,y1 REAL,x2 REAL,y2 REAL,score REAL,PRIMARY KEY(source,frame,block,workers,rank),
 FOREIGN KEY(source,frame,block,workers) REFERENCES frames) WITHOUT ROWID;
"""


def search(img,ref,pool):
    def one(j):
        return list(peaks(img,ref,j))
    indices=range(len(SPANS))
    batch=map(one,indices) if pool is None else pool.map(one,indices)
    return distinct(p for candidates in batch for p in candidates)


def measure(db,clips,tracker,name,path,ref,block,ordinal,workers,stop):
    controls={}
    for i,x,y,u,v,s in clips.execute("""SELECT frame,x1,y1,x2,y2,score FROM candidates
                                WHERE source=? ORDER BY frame,rank""",(name,)):
        controls.setdefault(i,[]).append(((x,y,u,v),s))
    decisions={(i,m):(j,r) for i,m,j,r in tracker.execute(
                    'SELECT frame,mode,rank,reason FROM decisions WHERE source=?',(name,))}
    pool=ThreadPoolExecutor(max_workers=workers) if workers>1 else None
    sequence=[]
    try:
        for i,t,img in stream(path,name,stop):
            if not sequence:
                search(img,ref,pool)
            start=perf_counter()
            found=search(img,ref,pool)
            elapsed=(perf_counter()-start)*1000
            control=controls.pop(i,[])
            if len(found)!=len(control):
                raise ValueError('different candidate count')
            change=max((abs(p.score-r[1]) for p,r in zip(found,control,strict=True)),default=0.)
            db.execute('INSERT INTO frames VALUES (?,?,?,?,?,?,?,?)',
                       (name,i,t,block,ordinal,workers,elapsed,change))
            for rank,(p,(xy,s)) in enumerate(zip(found,control,strict=True),1):
                if p.coords()!=xy or abs(p.score-s)>1.e-5:
                    db.execute('INSERT INTO changes VALUES (?,?,?,?,?,?,?,?,?,?)',
                               (name,i,block,workers,rank,*p.coords(),p.score))
            sequence.append((i,t,found))
    finally:
        if pool is not None:
            pool.shutdown(wait=True)
    for mode in MODES:
        actions=follow(((t,x) for _,t,x in sequence),mode)
        for (i,_,_),(hit,reason,_) in zip(sequence,actions,strict=True):
            decision=hit.rank if hit else None,reason
            db.execute('INSERT INTO choices VALUES (?,?,?,?,?,?,?,?,?)',
                       (name,i,block,workers,mode,*decision,*decisions.pop((i,mode))))
    if decisions or controls:
        raise ValueError('missing input frames')


def run(a,db,stop):
    cv2.setNumThreads(1)
    db.executescript(DDL)
    with read(a.source) as src,read(a.peaks) as clips,read(a.tracker) as tracker:
        def meta(d):
            return {k:json.loads(v) for k,v in d.execute('SELECT * FROM meta')}
        ref=meta(clips)
        base=meta(tracker)
        check=meta(db)['hashes']
        if (ref['study']!='peak_capture_v1' or base['study']!='peak_study_v1'
            or any(ref['hashes'][k]!=check[k] for k in ('bhx','bbu','source','rear_review','peak_capture',
                                                       'rear_peaks','rear_match','rear_contrast'))
            or any(base['hashes'][k]!=check[k] for k in ('peak_track','peaks','source'))
            or cv2.__version__!=ref['settings']['opencv']):
            raise ValueError('incompatible inputs')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(base)),
                        ('settings',json.dumps(dict(orders=ORDERS,threads=1,numpy=np.__version__,
                                                   opencv=cv2.__version__,modes=MODES)))])
        xy=src.execute('SELECT x1,y1,x2,y2 FROM frames WHERE source=? AND frame=?',SEED).fetchone()
        gray=next(cv2.cvtColor(x,cv2.COLOR_BGR2GRAY) for i,x in images(a.bhx,'bhx',stop) if i==SEED[1])
        template_pair=template(gray,xy)
        for block,order in enumerate(ORDERS):
            for ordinal,workers in enumerate(order):
                for name in sorted(SCHEDULE,reverse=bool((ordinal+block)%2)):
                    stop()
                    measure(db,clips,tracker,name,getattr(a,name),template_pair,block,ordinal,workers,stop)
                    db.commit()
                    print('Finished',block,ordinal,workers,name,flush=True)
    if (db.execute('SELECT count(*) FROM frames').fetchone()!=(829*18,) or
        db.execute('SELECT count(*) FROM choices').fetchone()!=(829*18*len(MODES),)):
        raise ValueError('incomplete trials')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','peaks','tracker','bhx','bbu','output'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    files={k:getattr(a,k) for k in ('source','peaks','tracker','bhx','bbu')}
    for k in ('peak_workers','peak_capture','rear_peaks','rear_match','peak_track',
              'rear_contrast','rear_review','rear_contrast_study','frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    create(a,'peak_workers_v1',files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
