"""Evaluate final scheduled report decisions as a displacement appears or clears."""
import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import numpy as np

from .frozen_pairs import create
from .transition_clock import CODES,FAULTS,METHODS,auxiliary,evaluate,plans

DDL="""
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 aircraft TEXT,start_s REAL,source TEXT UNIQUE,seed TEXT,variant INTEGER);
CREATE TABLE histories(id INTEGER REFERENCES takes,draw INTEGER,early INTEGER,late INTEGER,
 reason TEXT,previous_status TEXT,last_status TEXT,PRIMARY KEY(id,draw)) WITHOUT ROWID;
CREATE TABLE tests(test INTEGER PRIMARY KEY,event TEXT,shift_m INTEGER,span INTEGER,
 offsets_m TEXT,truth INTEGER,UNIQUE(event,shift_m,span));
CREATE TABLE clocks(clock INTEGER PRIMARY KEY,fault TEXT UNIQUE);
CREATE TABLE evidence(id INTEGER,clock INTEGER REFERENCES clocks,draw INTEGER,tags INTEGER,
 final_tag INTEGER,previous_low_m REAL,previous_high_m REAL,last_low_m REAL,last_high_m REAL,
 PRIMARY KEY(id,clock,draw),FOREIGN KEY(id,draw) REFERENCES histories) WITHOUT ROWID;
CREATE TABLE calls(clock INTEGER,test INTEGER REFERENCES tests,id INTEGER,draw INTEGER,
 low_m REAL,high_m REAL,agree2 INTEGER,tag_gate INTEGER,current_only INTEGER,
 confirm INTEGER,adjacent INTEGER,either INTEGER,PRIMARY KEY(clock,test,id,draw),
 FOREIGN KEY(id,clock,draw) REFERENCES evidence) WITHOUT ROWID;
CREATE VIEW results AS SELECT * FROM calls JOIN evidence USING(id,clock,draw)
 JOIN histories USING(id,draw) JOIN takes USING(id) JOIN tests USING(test) JOIN clocks USING(clock);
"""


def read(path):
    return closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True))


def value(x):
    return float(x) if np.isfinite(x) else None


def record(db,src,ref,take,tests,clocks,stop):
    i=take[0]
    variant=take[-1]
    db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?,?)',take)
    raw=list(src.execute("SELECT draw,early,late,reason FROM histories WHERE variant=? ORDER BY draw",
                         (variant,)))
    obs=list(src.execute("""SELECT draw,j,status,speed_mps,residual_m+extra500_m,relative_s,
             primary_s,age_s,age_jitter,missing_draw FROM observations WHERE variant=?
             AND j>=5 ORDER BY draw,j""",(variant,)))
    if [r[0] for r in raw]!=list(range(256)) or [r[:2] for r in obs]!=[
            (k,j) for k in range(256) for j in range(5,10)]:
        raise ValueError('missing input history')
    db.executemany('INSERT INTO histories VALUES (?,?,?,?,?,?,?)',
        ((i,*r,obs[5*j+3][2],obs[5*j+4][2]) for j,r in enumerate(raw)))
    data=np.array([(r[2]=='used',*r[3:]) for r in obs],float).reshape(256,5,-1)
    valid=np.array([r[3]=='ready' for r in raw])
    if not np.array_equal(data[:,:,0].sum(1),[r[2] for r in raw]):
        raise ValueError('support changed')
    ids=np.flatnonzero(valid).tolist()
    if not ids:
        if ref.execute("SELECT count(*) FROM support WHERE id=? AND reason='ready'",(i,)).fetchone()!=(0,):
            raise ValueError('parent had supported histories')
        return
    used,v,d,e,p,age,z,prob=data[valid].transpose(2,0,1)
    ok=used.astype(bool)
    for fault,clock in clocks.items():
        stop()
        w=auxiliary(age,z,prob,ok,fault)
        tag=np.isfinite(w)&ok
        for test,offsets in tests:
            lo,hi,a,b,actions=evaluate(d+offsets,v,ok,e,p,w)
            if not any(offsets):
                if fault in ('sparse','outage','shared'):
                    prior=ref.execute("""SELECT draw,low_m,high_m FROM results WHERE id=?
                        AND pattern='hidden500' AND fault=? AND method='agree2' AND reason='ready'
                        ORDER BY draw""",(i,fault)).fetchall()
                    np.testing.assert_allclose(prior,np.column_stack([ids,lo,hi]),atol=1.e-8,rtol=0.)
                db.executemany("INSERT INTO evidence VALUES (?,?,?,?,?,?,?,?,?)",
                     ((i,clock,j,int(tag[k].sum()),int(tag[k,-1]),value(a[k,-2]),value(b[k,-2]),
                       value(a[k,-1]),value(b[k,-1])) for k,j in enumerate(ids)))
            db.executemany("INSERT INTO calls VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                  ((clock,test,i,j,l,h,*states) for j,l,h,states in
                   zip(ids,lo.tolist(),hi.tolist(),actions.tolist(),strict=True)))
        db.commit()


def run(a,db,stop):
    db.executescript(DDL)
    with read(a.source) as src,read(a.controls) as ref:
        parent={k:json.loads(v) for k,v in ref.execute('SELECT * FROM meta')}
        hashes=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (parent['study']!='sparse_epochs_v1' or hashes['source']!=parent['hashes']['source']
                or parent['parent']['study']!='receipt_study_v1'):
            raise ValueError('incompatible controls')
        protocol=dict(methods=METHODS,codes=CODES,faults=FAULTS,extra_s=.5,threshold_m=20,
                      target='sign of final scheduled report displacement',bounds='metres')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(parent)),
                       ('protocol',json.dumps(protocol))])
        clocks={f:db.execute('INSERT INTO clocks VALUES (NULL,?)',(f,)).lastrowid for f in FAULTS}
        tests=[]
        for event,m,n,offsets in plans():
            test=db.execute('INSERT INTO tests VALUES (NULL,?,?,?,?,?)',
                   (event,m,n,json.dumps(offsets),int(np.sign(offsets[-1])))).lastrowid
            tests.append((test,offsets))
        rows=list(ref.execute('SELECT * FROM takes ORDER BY id'))
        if len(rows)!=15:
            raise ValueError('missing recordings')
        for take in rows:
            record(db,src,ref,take,tests,clocks,stop)
        if (db.execute('SELECT count(*) FROM histories').fetchone()!=(3840,) or
                db.execute('SELECT count(*) FROM calls').fetchone()!=(2832*len(tests)*len(clocks),)):
            raise ValueError('incomplete results')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','controls','output'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    names=('transition_clock','transition_study','sparse_epochs','timing_hints','frozen_pairs')
    files={k:Path(__file__).with_name(k+'.py') for k in names}
    create(a,'transition_study_v1',dict(files,source=a.source,controls=a.controls),
           lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
