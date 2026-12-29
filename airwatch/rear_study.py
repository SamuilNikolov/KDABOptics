"""Test rear-view engine-pair proposals against sparse manual checks on two clips."""
import argparse
from contextlib import closing
import csv
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3
from time import perf_counter

import cv2
import numpy as np

from .anchor_comparison import write
from .field_scale import digest
from .frozen_pairs import create
from .pass_checks import AIRPORTS
from .rear_match import METHODS,SPANS,SHAPE,D,error,propose,template
from .rear_review import SEED,SCHEDULE,WIDTH,images,reference,schedule
from .refresh_summary import quantile

CUTS=(0.,.35,.50,.65)
DDL="""
CREATE TABLE frames(source TEXT,frame INTEGER,t_s REAL,review TEXT,x1 REAL,y1 REAL,x2 REAL,y2 REAL,
 search_ms REAL,PRIMARY KEY(source,frame)) WITHOUT ROWID;
CREATE TABLE predictions(source TEXT,frame INTEGER,method TEXT,score REAL,
 a REAL,b REAL,c REAL,d REAL,maximum_px REAL,relative REAL,scale_bias REAL,reason TEXT,
 PRIMARY KEY(source,frame,method),FOREIGN KEY(source,frame) REFERENCES frames) WITHOUT ROWID;
CREATE VIEW observations AS SELECT * FROM frames JOIN predictions USING(source,frame);
"""


def labels(path):
    data={}
    with path.open(newline='',encoding='utf-8-sig') as file:
        for row in csv.DictReader(file):
            key=row['source'],int(row['frame'])
            status=row['status']
            xy=[row[x] for x in ('x1','y1','x2','y2')]
            if key in data or (status=='seed')!=(key==SEED):
                raise ValueError('duplicate frame or incorrect reference')
            if status in ('seed','both'):
                a,b,c,d=map(float,xy)
                _,w,h=AIRPORTS[key[0]][:3]
                if not (0<=a<c<WIDTH and min(b,d)>=0 and max(b,d)<round(h*WIDTH/w)):
                    raise ValueError('landmarks outside image')
                data[key]=(status,a,b,c,d)
            elif not any(xy) and status in ('blur','smoke','post','fence','occluded','unknown'):
                data[key]=(status,None,None,None,None)
            else:
                raise ValueError('invalid review')
    if data.keys()!={(k,i) for k in SCHEDULE for i in schedule(k)}:
        raise ValueError('incomplete labels')
    return data


def run(a,db,stop):
    db.executescript(DDL)
    cv2.setNumThreads(1)
    review=labels(a.labels)
    times=reference(a.context)
    conditions=dict(cuts=CUTS,methods=METHODS,spacings_px=SPANS,dimensions=SHAPE,
        separation_px=D,seed=SEED,width_px=WIDTH,opencv=cv2.__version__,numpy=np.__version__,
        units='presentation seconds, 480-wide pixels, milliseconds, fractional errors')
    db.execute("INSERT INTO meta VALUES ('settings',?)",(json.dumps(conditions),))
    raw={}
    for source in SCHEDULE:
        for i,x in images(getattr(a,source),source,stop):
            raw[source,i]=cv2.cvtColor(x,cv2.COLOR_BGR2GRAY)
    seed=template(raw[SEED],review[SEED][1:])
    # Only the seed coordinates enter the search. Freeze all outputs before scoring.
    outputs={}
    for key,image in raw.items():
        if key==SEED:
            continue
        stop()
        start=perf_counter()
        proposals=propose(image,seed)
        outputs[key]=(proposals,(perf_counter()-start)*1000.)
    with closing(sqlite3.connect(a.context.resolve().as_uri()+'?mode=ro',uri=True)) as parent:
        for key,(status,*centers) in review.items():
            source,i=key
            db.execute('INSERT INTO frames VALUES (?,?,?,?,?,?,?,?,?)',
                       (*key,times[key],status,*centers,None if key==SEED else outputs[key][1]))
            if key==SEED:
                continue
            old=parent.execute("SELECT x1,y1,x2,y2 FROM observations WHERE source=? AND frame=?",key).fetchone()
            factor=WIDTH/AIRPORTS[source][1]
            reference_pair=None if old[0] is None else tuple((v+.5)*factor-.5 for v in old)
            candidates={m:(p.score,p.coords()) if p is not None else (None,None)
                        for m,p in outputs[key][0].items()}
            candidates['front']=(None,reference_pair)
            for m,(score,xy) in candidates.items():
                errors=(None,)*3
                if xy is None:
                    reason='no_pair'
                elif status!='both':
                    reason='uncertain'
                else:
                    errors=error(xy,centers)
                    reason='scored'
                db.execute('INSERT INTO predictions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                           (*key,m,score,*(xy or (None,)*4),*errors,reason))
    if db.execute('SELECT count(*) FROM predictions').fetchone()!=(282,):
        raise ValueError('incomplete experiment')


def collect(db):
    db.row_factory=sqlite3.Row
    for source in SCHEDULE:
        for method in ('front',*METHODS):
            rows=list(db.execute("SELECT * FROM observations WHERE source=? AND method=? ORDER BY frame",
                                 (source,method)))
            if len(rows)!=24-int(source==SEED[0]):
                raise ValueError('missing exposure')
            for cutoff in ((0.,) if method=='front' else CUTS):
                visible=[r for r in rows if r['review']=='both']
                proposed=[r for r in rows if r['reason']!='no_pair' and
                           (method=='front' or r['score']>=cutoff)]
                scored=[r for r in proposed if r['review']=='both']
                quality=[r['relative'] for r in scored]
                timings=[r['search_ms'] for r in rows] if method!='front' else []
                yield dict(source=source,method=method,cutoff=cutoff,scheduled=len(rows),
                    visible=len(visible),uncertain=len(rows)-len(visible),issued=len(proposed),
                    issued_uncertain=len(proposed)-len(scored),withheld_visible=len(visible)-len(scored),
                    within05=sum(x<=.05 for x in quality),within10=sum(x<=.10 for x in quality),
                    within15=sum(x<=.15 for x in quality),outside10=sum(x>.10 for x in quality),
                    median_relative=quantile(quality,.5),median_max_px=quantile([r['maximum_px'] for r in scored],.5),
                    median_abs_spacing=quantile([abs(r['scale_bias']) for r in scored],.5),
                    all_search_ms_median=quantile(timings,.5),all_search_ms_p95=quantile(timings,.95))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('context','bhx','bbu','labels','output','csv'):
        p.add_argument(k,type=Path)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('fresh output required')
    files={k:getattr(a,k) for k in ('context','bhx','bbu','labels')}
    for k in ('rear_study','rear_match','rear_review','pass_checks','frozen_pairs','refresh_summary'):
        files[k]=Path(__file__).with_name(k+'.py')
    create(a,'rear_study_v1',files,lambda db,stop:run(a,db,stop))
    with closing(sqlite3.connect(a.output.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        rows=list(collect(db))
    write(a.csv,rows)
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
