"""Test sampled-frame continuity and abstention on two existing rear-view reviews."""
import argparse
from contextlib import closing
import csv
from datetime import datetime, timezone
import json
from math import hypot
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from .field_scale import digest
from .rear_sequence import CENTER, GRIDS, HISTORY_S, RULES, SCALE, Pair, follow

DDL="""
PRAGMA user_version=1;
PRAGMA foreign_keys=ON;
CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);
CREATE TABLE frames(source TEXT,frame INTEGER,t_s REAL,review TEXT,possible INTEGER,
 PRIMARY KEY(source,frame),UNIQUE(source,t_s)) WITHOUT ROWID;
CREATE TABLE outcomes(source TEXT,frame INTEGER,method TEXT,reason TEXT,grid TEXT,score REAL,
 witness_s REAL,witness_grid TEXT,relative REAL,result TEXT,PRIMARY KEY(source,frame,method),
 FOREIGN KEY(source,frame) REFERENCES frames,FOREIGN KEY(source,witness_s) REFERENCES frames(source,t_s))
 WITHOUT ROWID;
CREATE VIEW results AS SELECT * FROM frames JOIN outcomes USING(source,frame);
"""


def relative(pair,xy):
    if xy[2]<=xy[0]:
        raise ValueError('invalid annotation')
    return max(hypot(pair.xy[i]-xy[i],pair.xy[i+1]-xy[i+1]) for i in (0,2))/hypot(
        xy[0]-xy[2],xy[1]-xy[3])


def one(db,src,name):
    # The order, proposals and decisions are independent of review status.
    samples=list(src.execute("""SELECT f.frame,f.t_s,c.mode,c.score,c.a,c.b,c.c,c.d
              FROM frames f JOIN calls c USING(source,frame) WHERE source=? AND repetition=0
              ORDER BY f.t_s,c.mode""",(name,)))
    times={}
    by={}
    for i,t,grid,score,*xy in samples:
        if grid in by.setdefault(i,{}) or times.setdefault(i,t)!=t:
            raise ValueError('inconsistent frame')
        by[i][grid]=None if score is None else Pair(grid,score,tuple(xy))
    if any(set(items)!=set(GRIDS) for items in by.values()):
        raise ValueError('missing spacing search')
    stream=[(times[i],[p for p in by[i].values() if p is not None]) for i in by]
    decisions={k:list(follow(stream,k)) for k in RULES}
    reviews={i:(label,xy) for i,label,*xy in src.execute(
        "SELECT frame,review,x1,y1,x2,y2 FROM frames WHERE source=? AND review!='seed'",(name,))}
    if by.keys()!=reviews.keys() or len(reviews)!=(23 if name=='bhx' else 24):
        raise ValueError('missing image or template leakage')
    for j,i in enumerate(by):
        label,xy=reviews[i]
        scored=label=='both'
        possible=int(any(p and relative(p,xy)<=.1 for p in by[i].values())) if scored else None
        db.execute('INSERT INTO frames VALUES (?,?,?,?,?)',(name,i,times[i],label,possible))
        for key,actions in decisions.items():
            hit,reason,previous=actions[j]
            error=relative(hit,xy) if hit and scored else None
            result=('uncertain' if not scored else 'abstain' if not hit
                    else 'correct' if error<=.1 else 'wrong')
            if key=='full':
                expected=src.execute("""SELECT relative FROM calls WHERE source=? AND frame=?
                                    AND mode='full' AND repetition=0""",(name,i)).fetchone()[0]
                if (error is None)!=(expected is None) or error is not None and abs(error-expected)>1.e-7:
                    raise ValueError('reference error changed')
            db.execute('INSERT INTO outcomes VALUES (?,?,?,?,?,?,?,?,?,?)',
                       (name,i,key,reason,hit.grid if hit else None,hit.score if hit else None,
                        previous[0] if previous else None,previous[1].grid if previous else None,
                        error,result))


def summarize(db):
    db.row_factory=sqlite3.Row
    for name in ('bhx','bbu'):
        def rows(method):
            return list(db.execute("""SELECT * FROM results WHERE source=? AND method=?
                                      ORDER BY t_s""",(name,method)))
        baseline=rows('full')
        for method in RULES:
            all_rows=rows(method)
            pairs=list(zip(all_rows,baseline,strict=True))
            if any(a['frame']!=b['frame'] for a,b in pairs):
                raise ValueError('unmatched decisions')
            known=[r for r in all_rows if r['review']=='both']
            unsure=[r for r in all_rows if r['review']!='both']
            yield dict(source=name,method=method,scorable=len(known),possible=sum(r['possible'] for r in known),
                correct=sum(r['result']=='correct' for r in known),
                within05=sum(r['relative'] is not None and r['relative']<=.05 for r in known),
                wrong=sum(r['result']=='wrong' for r in known),
                abstain=sum(r['result']=='abstain' for r in known),
                weak=sum(r['reason']=='weak' for r in known),
                unconfirmed=sum(r['reason']=='unconfirmed' for r in known),
                added=sum(a['result']=='correct' and b['result']!='correct' for a,b in pairs),
                lost=sum(a['result']!='correct' and b['result']=='correct' for a,b in pairs),
                uncertain=len(unsure),uncertain_accepted=sum(r['reason']=='accepted' for r in unsure))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source','output','csv'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if (a.until.tzinfo is None or a.output.suffix!='.sqlite'
            or any(f.exists() for f in (proof,a.csv,a.output))):
        p.error('new local files and an offset-aware deadline required')
    def check():
        if (datetime.now(timezone.utc)>=a.until or
                any((d/'STOP').exists() for d in (a.output.parent,*a.stop_dir))):
            raise InterruptedError('stop or deadline')
    check()
    def hashes():
        return dict(source=digest(a.source),study=digest(Path(__file__)),
                    rules=digest(Path(__file__).with_name('rear_sequence.py')))
    version=hashes()
    with TemporaryDirectory(dir=a.output.parent) as tmp:
        path=Path(tmp)/'archive.sqlite'
        with closing(sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)) as src, \
                closing(sqlite3.connect(path)) as db:
            db.executescript(DDL)
            parent={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
            if parent['study']!='axial_study_v1':
                raise ValueError('different controls')
            meta=dict(study='rear_sequence_v1',hashes=version,parent=parent,
                      utc=datetime.now(timezone.utc).isoformat(),limits=dict(scale=SCALE,
                      center=CENTER,history_s=HISTORY_S,rules=RULES,grids=GRIDS,repetition=0))
            db.executemany('INSERT INTO meta VALUES (?,?)',((k,json.dumps(v)) for k,v in meta.items()))
            for name in ('bhx','bbu'):
                check()
                one(db,src,name)
            db.commit()
            if (db.execute('PRAGMA quick_check').fetchone()!=('ok',)
                    or db.execute('PRAGMA foreign_key_check').fetchone()
                    or db.execute('SELECT count(*) FROM outcomes').fetchone()!=(376,)):
                raise ValueError('incomplete outcomes')
            summary=list(summarize(db))
        check()
        if version!=hashes() or a.output.exists():
            raise ValueError('changed input or occupied destination')
        path.rename(a.output)
    with a.csv.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(summary[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(summary)
    with proof.open('x') as f:
        json.dump(dict(version=1,source=digest(a.output),csv=digest(a.csv),hashes=version),f)


if __name__=='__main__':
    main()
