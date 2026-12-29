"""Repeated CPU measurements of one rear detector, with paired scale ablations."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from .anchor_comparison import write
from .axial_search import MODES,REPEATS,axial,order
from .field_scale import digest
from .frozen_pairs import create
from .rear_contrast_study import read
from .rear_match import SPANS,error,template
from .rear_review import SCHEDULE,SEED,images
from .refresh_summary import quantile

DDL="""
CREATE TABLE frames(source TEXT,frame INTEGER,t_s REAL,review TEXT,x1 REAL,y1 REAL,x2 REAL,y2 REAL,
 PRIMARY KEY(source,frame)) WITHOUT ROWID;
CREATE TABLE calls(source TEXT,frame INTEGER,mode TEXT,repetition INTEGER,ordinal INTEGER,
 checked TEXT,elapsed_ms REAL,score REAL,a REAL,b REAL,c REAL,d REAL,reason TEXT,
 relative REAL,PRIMARY KEY(source,frame,mode,repetition),
 FOREIGN KEY(source,frame) REFERENCES frames) WITHOUT ROWID;
"""


def run(a,db,stop):
    cv2.setNumThreads(1)
    db.executescript(DDL)
    with read(a.source) as src:
        meta={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
        hashes=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (meta['study']!='rear_contrast_v1' or meta['parent']['settings']['opencv']!=cv2.__version__
                or any(meta['hashes'][k]!=hashes[k] for k in
                       ('rear_match','rear_review','rear_contrast','bhx','bbu'))):
            raise ValueError('different parent or schedule')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(meta)),
            ('conditions',json.dumps(dict(modes=MODES,repeats=REPEATS,spacings_px=SPANS,
                                    threads=1,opencv=cv2.__version__,numpy=np.__version__)))])
        frames={(k,i):cv2.cvtColor(im,cv2.COLOR_BGR2GRAY) for k in SCHEDULE
                for i,im in images(getattr(a,k),k,stop)}
        ref=src.execute("SELECT x1,y1,x2,y2 FROM frames WHERE source=? AND frame=?",SEED).fetchone()
        seed=template(frames[SEED],ref)
        measured={}
        for rep in range(REPEATS):
            for key in sorted(frames,reverse=bool(rep%2)):
                if key==SEED:
                    continue
                stop()
                for ordinal,mode in enumerate(order(rep)):
                    t=perf_counter()
                    hit,grid=axial(frames[key],seed,mode)
                    elapsed=(perf_counter()-t)*1000.
                    coords=(None,)*5 if hit is None else (hit.score,*hit.coords())
                    measured[key,rep,mode]=ordinal,elapsed,grid,coords
            print('Completed block',rep+1,flush=True)
        db.executemany('INSERT INTO frames VALUES (?,?,?,?,?,?,?,?)',
                       src.execute("SELECT source,frame,t_s,review,x1,y1,x2,y2 FROM frames"))
        for (key,rep,mode),(ordinal,elapsed,grid,coords) in measured.items():
            baseline=measured[key,0,mode][-1]
            if coords[1:]!=baseline[1:] or grid!=measured[key,0,mode][-2]:
                raise ValueError('changed proposal across replicates')
            if coords!=baseline:
                np.testing.assert_allclose(coords,baseline,rtol=0.,atol=1.e-5)
            if mode=='full':
                prior=src.execute("""SELECT score,a,b,c,d FROM predictions WHERE
                       source=? AND frame=? AND method='axial'""",key).fetchone()
                np.testing.assert_allclose(coords[1:],prior[1:],rtol=0.,atol=1.e-7)
                np.testing.assert_allclose(coords[0],prior[0],rtol=0.,atol=1.e-5)
            review,*xy=db.execute("""SELECT review,x1,y1,x2,y2 FROM frames WHERE
                                    source=? AND frame=?""",key).fetchone()
            reason='no_pair' if coords[0] is None else 'uncertain' if review!='both' else 'scored'
            relative=error(coords[1:],xy)[1] if reason=='scored' else None
            db.execute('INSERT INTO calls VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (*key,mode,rep,ordinal,json.dumps(grid),elapsed,*coords,reason,relative))
    if db.execute('SELECT count(*) FROM calls').fetchone()!=(752,):
        raise ValueError('missing calls')


def collect(db):
    import sqlite3
    db.row_factory=sqlite3.Row
    for source in SCHEDULE:
        def hits(mode):
            return {i for i, in db.execute("""SELECT frame FROM calls WHERE source=? AND
                      mode=? AND repetition=0 AND relative<=.1""",(source,mode))}
        control=hits('full')
        for mode in MODES:
            rows=list(db.execute("SELECT * FROM calls WHERE source=? AND mode=?",(source,mode)))
            single=[r for r in rows if r['repetition']==0]
            times=[r['elapsed_ms'] for r in rows]
            yes=hits(mode)
            yield dict(source=source,mode=mode,frames=len(single),measurements=len(times),
                       uncertain=sum(r['reason']=='uncertain' for r in single),
                       within05=sum(r['relative'] is not None and r['relative']<=.05 for r in single),
                       within10=len(yes),added=len(yes-control),lost=len(control-yes),
                       outside10=sum(r['relative'] is not None and r['relative']>.10 for r in single),
                       no_pair=sum(r['reason']=='no_pair' for r in single),
                       scales_min=min(len(json.loads(r['checked'])) for r in single),
                       scales_max=max(len(json.loads(r['checked'])) for r in single),
                       p50_ms=quantile(times,.5),p95_ms=quantile(times,.95),
                       over33=sum(t>1000/30 for t in times),over50=sum(t>50 for t in times))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','bhx','bbu','output','csv'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new output required')
    files={k:getattr(a,k) for k in ('source','bhx','bbu')}
    for k in ('rear_match','rear_review','rear_contrast','rear_contrast_study','axial_search',
              'axial_study','frozen_pairs','refresh_summary','anchor_comparison'):
        files[k]=Path(__file__).with_name(k+'.py')
    create(a,'axial_study_v1',files,lambda db,stop:run(a,db,stop))
    with read(a.output) as db:
        write(a.csv,list(collect(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
