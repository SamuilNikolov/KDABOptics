"""Benchmark complete 17-scale searches with bounded workers and no frame queue."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from itertools import permutations
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from .anchor_comparison import write
from .field_scale import digest
from .frozen_pairs import create
from .rear_contrast import pairs
from .rear_contrast_study import read
from .rear_match import D,SHAPE,SPANS,X,Y,Proposal,gradient,prepare,template
from .rear_review import SCHEDULE,SEED,images
from .refresh_summary import quantile

WORKERS=(1,2,3)
ORDERS=tuple(permutations(WORKERS))*2
DDL="""
CREATE TABLE timings(source TEXT,frame INTEGER,block INTEGER,ordinal INTEGER,workers INTEGER,
 seconds REAL,score REAL,x1 REAL,y1 REAL,x2 REAL,y2 REAL,score_delta REAL,
 PRIMARY KEY(source,frame,block,workers)) WITHOUT ROWID;
"""


def single(gray,ref,j):
    h,w=gray.shape
    H,W=round(h*D/SPANS[j]),round(w*D/SPANS[j])
    if H<SHAPE[0] or W<SHAPE[1]:
        return None
    scaled=cv2.resize(gray,(W,H),interpolation=cv2.INTER_AREA if W<=w else cv2.INTER_LINEAR)
    a=prepare(scaled)
    light=cv2.matchTemplate(a,ref[0],cv2.TM_CCOEFF_NORMED)
    edge=cv2.matchTemplate(gradient(a),ref[1],cv2.TM_CCOEFF_NORMED)
    sig=cv2.GaussianBlur(a,(0,0),1.)
    neighbors=np.minimum(np.minimum(np.roll(sig,4,0),np.roll(sig,-4,0)),
                         np.minimum(np.roll(sig,4,1),np.roll(sig,-4,1)))
    z=np.maximum(neighbors-sig,0.)
    score,dy=pairs(z/(z+7.),*light.shape)
    _,s,_,(l,t)=cv2.minMaxLoc(.4*((light+edge)*.5)+.6*score)
    if s<=0.:
        return None
    u=(l+X+.5)*w/W-.5
    v=(t+Y+.5)*h/H-.5
    offset=float(dy[t,l])*h/H
    d=D*w/W
    return Proposal(u-d/2.,v-offset,u+d/2.,v+offset,s,d)


def search(gray,ref,executor):
    def task(j):
        return single(gray,ref,j)
    keys=range(len(SPANS))
    # Reading in scale order gives the smaller spacing precedence on exact ties.
    proposals=map(task,keys) if executor is None else executor.map(task,keys)
    return max((p for p in proposals if p is not None),key=lambda p:p.score,default=None)


def run(a,db,stop):
    cv2.setNumThreads(1)
    db.executescript(DDL)
    with read(a.source) as src:
        meta={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
        hashes=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (meta['study']!='axial_study_v1' or meta['conditions']['opencv']!=cv2.__version__
                or any(meta['hashes'][k]!=hashes[k] for k in
                       ('rear_review','rear_contrast','rear_match','axial_search','bhx','bbu'))):
            raise ValueError('different parent')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(meta)),
             ('conditions',json.dumps(dict(orders=ORDERS,worker_threads=1,spans=SPANS,
                         opencv=cv2.__version__,numpy=np.__version__)))])
        frames={(s,i):cv2.cvtColor(img,cv2.COLOR_BGR2GRAY) for s in SCHEDULE
                for i,img in images(getattr(a,s),s,stop)}
        item=src.execute('SELECT x1,y1,x2,y2 FROM frames WHERE source=? AND frame=?',SEED).fetchone()
        ref=template(frames.pop(SEED),item)
        controls={(k,i):(score,x,y,u,v) for k,i,score,x,y,u,v in src.execute(
           "SELECT source,frame,score,a,b,c,d FROM calls WHERE repetition=0 AND mode='full'")}
        if controls.keys()!=frames.keys():
            raise ValueError('missing controls')
    for block,order in enumerate(ORDERS):
        for ordinal,workers in enumerate(order):
            stop()
            pool=ThreadPoolExecutor(max_workers=workers) if workers>1 else None
            try:
                keys=sorted(frames,reverse=bool(block%2))
                search(frames[keys[0]],ref,pool)
                for k in keys:
                    stop()
                    start=perf_counter()
                    proposal=search(frames[k],ref,pool)
                    elapsed=perf_counter()-start
                    if proposal is None or proposal.coords()!=controls[k][1:]:
                        raise ValueError('different candidate')
                    change=proposal.score-controls[k][0]
                    if abs(change)>1.e-5:
                        raise ValueError('different score')
                    db.execute('INSERT INTO timings VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                          (*k,block,ordinal,workers,elapsed,proposal.score,*proposal.coords(),change))
            finally:
                if pool is not None:
                    pool.shutdown(wait=True)
        db.commit()
        print('Finished block',block+1,'of',len(ORDERS),flush=True)
    if db.execute('SELECT count(*) FROM timings').fetchone()!=(1692,):
        raise ValueError('incomplete schedule')


def summary(db):
    for source in SCHEDULE:
        def values(n):
            return {(frame,block):1000.*s for frame,block,s in db.execute(
                 'SELECT frame,block,seconds FROM timings WHERE source=? AND workers=?',(source,n))}
        base=values(1)
        for n in WORKERS:
            a=values(n)
            if a.keys()!=base.keys():
                raise ValueError('unpaired exposures')
            durations=list(a.values())
            yield dict(source=source,workers=n,frames=len({k[0] for k in a}),measurements=len(a),
                p50_ms=quantile(durations,.5),p95_ms=quantile(durations,.95),max_ms=quantile(durations,1.),
                change_ms=quantile([a[k]-base[k] for k in a],.5),
                over33=sum(x>1000/30 for x in durations),over50=sum(x>50 for x in durations),
                added33=sum(base[k]<=1000/30<a[k] for k in a),saved33=sum(a[k]<=1000/30<base[k] for k in a))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','bhx','bbu','output','csv'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new output required')
    files={k:getattr(a,k) for k in ('source','bhx','bbu')}
    for k in ('parallel_axial','axial_search','rear_review','rear_contrast','rear_match',
              'refresh_summary','frozen_pairs','anchor_comparison'):
        files[k]=Path(__file__).with_name(k+'.py')
    create(a,'parallel_axial_v1',files,lambda db,stop:run(a,db,stop))
    with read(a.output) as db:
        write(a.csv,list(summary(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
