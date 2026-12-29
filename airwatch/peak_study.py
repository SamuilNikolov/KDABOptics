"""Compare causal decisions and candidate ceilings, preserving all intervening frames."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from time import perf_counter

from .anchor_comparison import write
from .field_scale import digest
from .frozen_pairs import create
from .peak_track import CAP, FLOOR, GAP, MODES, follow
from .rear_contrast_study import read
from .rear_match import Proposal, error
from .rear_review import SCHEDULE, SEED
from .refresh_summary import quantile

DDL="""
CREATE TABLE samples(source TEXT,frame INTEGER,t_s REAL,review TEXT,elapsed_ms REAL,n INTEGER,
 PRIMARY KEY(source,frame)) WITHOUT ROWID;
CREATE TABLE paths(source TEXT,frame INTEGER,mode TEXT,rank INTEGER,merit REAL,length INTEGER,
 parent_frame INTEGER,parent_rank INTEGER,PRIMARY KEY(source,frame,mode,rank),
 FOREIGN KEY(source,frame) REFERENCES samples,
 FOREIGN KEY(source,parent_frame,mode,parent_rank) REFERENCES paths) WITHOUT ROWID;
CREATE TABLE decisions(source TEXT,frame INTEGER,mode TEXT,rank INTEGER,reason TEXT,tracker_ms REAL,
 PRIMARY KEY(source,frame,mode),FOREIGN KEY(source,frame) REFERENCES samples,
 FOREIGN KEY(source,frame,mode,rank) REFERENCES paths) WITHOUT ROWID;
CREATE TABLE scores(source TEXT,frame INTEGER,rank INTEGER,relative REAL,spacing_error REAL,
 PRIMARY KEY(source,frame,rank),FOREIGN KEY(source,frame) REFERENCES samples) WITHOUT ROWID;
CREATE VIEW results AS SELECT * FROM samples JOIN decisions USING(source,frame)
 LEFT JOIN scores USING(source,frame,rank);
"""


def one(name,db,source,clips,stop):
    rows=list(clips.execute("""SELECT frame,t_s,elapsed_ms,n,reviewed FROM exposures
                              WHERE source=? ORDER BY frame""",(name,)))
    options={i:[] for i,*_ in rows}
    for i,j,s,x,y,u,v,d in clips.execute("""SELECT frame,rank,score,x1,y1,x2,y2,spacing
                        FROM candidates WHERE source=? ORDER BY frame,rank""",(name,)):
        if j!=len(options[i])+1:
            raise ValueError('missing rank')
        options[i].append(Proposal(x,y,u,v,s,d))
    if any(len(options[i])!=n or (name,i)==SEED for i,t,elapsed,n,_ in rows):
        raise ValueError('candidate count or seed error')
    db.executemany('INSERT INTO samples VALUES (?,?,?,NULL,?,?)',
                   ((name,i,t,elapsed,n) for i,t,elapsed,n,_ in rows))
    inputs=[(t,options[i]) for i,t,*_ in rows]
    for mode in MODES:
        stop()
        tracker=follow(inputs,mode)
        prev=None
        for i,*_ in rows:
            start=perf_counter()
            hit,reason,paths=next(tracker)
            elapsed=(perf_counter()-start)*1000
            db.executemany('INSERT INTO paths VALUES (?,?,?,?,?,?,?,?)',
                 ((name,i,mode,p.rank,p.merit,p.frames,prev if p.parent else None,p.parent) for p in paths))
            db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?)',
                       (name,i,mode,hit.rank if hit else None,reason,elapsed))
            prev=i
    # Attach annotations only after the full sequence of predictions is fixed.
    reviews={i:(r,xy) for i,r,*xy in source.execute("""SELECT frame,review,x1,y1,x2,y2
                        FROM frames WHERE source=? AND review!='seed'""",(name,))}
    if reviews.keys()!={i for i,_,_,_,checked in rows if checked}:
        raise ValueError('review schedule mismatch')
    for i,(r,xy) in reviews.items():
        db.execute('UPDATE samples SET review=? WHERE source=? AND frame=?',(r,name,i))
        if r!='both':
            continue
        for j,p in enumerate(options[i],1):
            _,relative,span=error(p.coords(),xy)
            if j==1:
                prior=source.execute("""SELECT relative FROM calls WHERE source=? AND frame=?
                           AND mode='full' AND repetition=0""",(name,i)).fetchone()[0]
                if abs(prior-relative)>1.e-7:
                    raise ValueError('changed score')
            db.execute('INSERT INTO scores VALUES (?,?,?,?,?)',(name,i,j,relative,span))


def run(a,db,stop):
    db.executescript(DDL)
    with read(a.source) as source,read(a.peaks) as clips:
        meta={k:json.loads(v) for k,v in clips.execute('SELECT * FROM meta')}
        hashes=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (meta['study']!='peak_capture_v1' or
                 any(meta['hashes'][k]!=hashes[k] for k in ('source','rear_peaks','rear_match','rear_review'))):
            raise ValueError('different candidate archive')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(meta)),
                 ('settings',json.dumps(dict(modes=MODES,gap=GAP,cap=CAP,floor=FLOOR)))])
        for name in SCHEDULE:
            one(name,db,source,clips,stop)
    if db.execute('SELECT count(*) FROM decisions').fetchone()!=(len(MODES)*829,):
        raise ValueError('missing decisions')


def summary(db):
    db.row_factory=sqlite3.Row
    for name in SCHEDULE:
        baseline=None
        for mode,(limit,_,_) in MODES.items():
            rows=list(db.execute('SELECT * FROM results WHERE source=? AND mode=? ORDER BY frame',(name,mode)))
            known=[r for r in rows if r['review']=='both']
            uncertain=[r for r in rows if r['review'] and r['review']!='both']
            ceilings=[r[0] for r in db.execute('''SELECT min(relative) FROM scores WHERE source=?
                         AND rank<=? GROUP BY frame''',(name,limit))]
            def within(limit):
                return {r['frame'] for r in known if r['relative'] is not None and r['relative']<=limit}
            correct=within(.1)
            if mode=='winner':
                baseline=correct
            if len(known)!=19 or any((r['rank'] is None)!=(r['relative'] is None) for r in known):
                raise ValueError('missing review or prediction')
            issued=sum(r['rank'] is not None for r in known)
            yield dict(source=name,mode=mode,limit=limit,exposures=len(rows),
                       issued_all=sum(r['rank'] is not None for r in rows),
                       candidate_p50_ms=quantile([r['elapsed_ms'] for r in rows],.5),
                       candidate_p95_ms=quantile([r['elapsed_ms'] for r in rows],.95),
                       selection_p95_ms=quantile([r['tracker_ms'] for r in rows],.95),
                       scorable=len(known),correct=len(correct),within05=len(within(.05)),
                       wrong=issued-len(correct),withheld=len(known)-issued,
                       added=len(correct-baseline),lost=len(baseline-correct),
                       upper10=sum(v<=.1 for v in ceilings),upper05=sum(v<=.05 for v in ceilings),
                       uncertain=len(uncertain),uncertain_issued=sum(r['rank'] is not None for r in uncertain))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','peaks','output','csv'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('fresh output required')
    files={k:getattr(a,k) for k in ('source','peaks')}
    for k in ('peak_study','peak_track','rear_peaks','rear_match','rear_review','rear_contrast_study',
              'frozen_pairs','refresh_summary','anchor_comparison'):
        files[k]=Path(__file__).with_name(k+'.py')
    create(a,'peak_study_v1',files,lambda db,stop:run(a,db,stop))
    with read(a.output) as db:
        write(a.csv,list(summary(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
