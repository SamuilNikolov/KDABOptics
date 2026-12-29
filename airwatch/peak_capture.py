"""Replay both rear-view clips, retaining spatial alternatives before seeing any test labels."""
import argparse
from datetime import datetime
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from .frozen_pairs import create
from .pass_checks import AIRPORTS
from .rear_contrast_study import read
from .rear_match import SPANS, template
from .rear_peaks import CENTER, LOG_SPAN, MAX_KEEP, PER_SCALE, RADIUS, candidates
from .rear_review import SCHEDULE, SEED, WIDTH, images, schedule

DDL="""
CREATE TABLE exposures(source TEXT,frame INTEGER,t_s REAL,reviewed INTEGER,
 elapsed_ms REAL,n INTEGER,reason TEXT,PRIMARY KEY(source,frame),UNIQUE(source,t_s)) WITHOUT ROWID;
CREATE TABLE candidates(source TEXT,frame INTEGER,rank INTEGER,score REAL,
 x1 REAL,y1 REAL,x2 REAL,y2 REAL,spacing REAL,PRIMARY KEY(source,frame,rank),
 FOREIGN KEY(source,frame) REFERENCES exposures) WITHOUT ROWID;
"""


def stream(path,name,stop):
    _,w,h,*_=AIRPORTS[name]
    slots=schedule(name)
    size=(WIDTH,round(h*WIDTH/w))
    cap=cv2.VideoCapture(str(path),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
    last=-1.
    try:
        for i in range(slots[-1]+1):
            if i%30==0:
                stop()
            if not cap.grab():
                raise ValueError('short recording')
            if i<slots[0] or (name,i)==SEED:
                continue
            ok,img=cap.retrieve()
            if not ok or img.shape!=(h,w,3):
                raise ValueError('dimensions changed')
            t=cap.get(cv2.CAP_PROP_POS_MSEC)*.001
            if not np.isfinite(t) or t<=last:
                raise ValueError('invalid exposure time')
            last=t
            yield i,t,cv2.cvtColor(cv2.resize(img,size,interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
    finally:
        cap.release()


def run(a,db,stop):
    cv2.setNumThreads(1)
    db.executescript(DDL)
    with read(a.source) as src:
        meta={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
        hashes=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (meta['study']!='axial_study_v1' or meta['conditions']['opencv']!=cv2.__version__
                or any(meta['hashes'][k]!=hashes[k] for k in
                       ('rear_review','rear_contrast','rear_match','axial_search','bhx','bbu'))):
            raise ValueError('different recording or detector')
        spec=dict(per_scale=PER_SCALE,radius_px=RADIUS,max_keep=MAX_KEEP,center=CENTER,
                  log_span=LOG_SPAN,spans=SPANS,seed=SEED,width=WIDTH,
                  opencv=cv2.__version__,numpy=np.__version__,threads=1)
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(meta)),
                                                       ('settings',json.dumps(spec))])
        item=src.execute('SELECT x1,y1,x2,y2 FROM frames WHERE source=? AND frame=?',SEED).fetchone()
        gray=next(cv2.cvtColor(x,cv2.COLOR_BGR2GRAY) for i,x in images(a.bhx,'bhx',stop) if i==SEED[1])
        ref=template(gray,item)
        controls={(k,i):(t,score,x,y,u,v) for k,i,t,score,x,y,u,v in src.execute(
            """SELECT source,frame,t_s,score,a,b,c,d FROM calls JOIN frames USING(source,frame)
               WHERE repetition=0 AND mode='full'""")}
    if len(controls)!=47:
        raise ValueError('missing controls')
    for name in SCHEDULE:
        slots=schedule(name)
        for i,t,img in stream(getattr(a,name),name,stop):
            start=perf_counter()
            found=candidates(img,ref)
            elapsed=(perf_counter()-start)*1000
            if i in slots:
                prior,s,*coords=controls.pop((name,i))
                if (not found or found[0].coords()!=tuple(coords)
                        or abs(found[0].score-s)>1.e-5 or abs(t-prior)>1.e-6):
                    raise ValueError('winner or time differs from the archived control')
            db.execute('INSERT INTO exposures VALUES (?,?,?,?,?,?,?)',
                       (name,i,t,int(i in slots),elapsed,len(found),'ok' if found else 'no_candidate'))
            db.executemany('INSERT INTO candidates VALUES (?,?,?,?,?,?,?,?,?)',
                    ((name,i,j,p.score,*p.coords(),p.spacing) for j,p in enumerate(found,1)))
            if (i-slots[0]+1)%100==0:
                print(name,i-slots[0]+1,'frames examined',flush=True)
        db.commit()
    if controls or db.execute('SELECT count(*) FROM exposures').fetchone()!=(829,):
        raise ValueError('missing frames')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','bhx','bbu','output'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    files={k:getattr(a,k) for k in ('source','bhx','bbu')}
    for k in ('rear_peaks','peak_capture','axial_search','rear_review','rear_contrast',
              'rear_contrast_study','rear_match','pass_checks','frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    create(a,'peak_capture_v1',files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
