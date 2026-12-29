"""Retain corroboration and censoring for every KDAB history and clock."""
import argparse
from contextlib import closing
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

import numpy as np

from .anchor_comparison import write
from .distinct_reports import RULES,confirm,summary
from .field_scale import digest
from .frozen_pairs import create
from .rolling_evidence import CHANGE,CLOCKS,CODES,N,PRE,RULES as INPUTS,decode,encode,marks,plans,rolling

DDL="""
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,source TEXT UNIQUE,first_slot INTEGER);
CREATE TABLE histories(id INTEGER REFERENCES takes,draw INTEGER,offset_s REAL,
 PRIMARY KEY(id,draw)) WITHOUT ROWID;
CREATE TABLE tests(test INTEGER PRIMARY KEY,clock TEXT,event TEXT,shift_m INTEGER,target INTEGER,
 UNIQUE(clock,event,shift_m));
CREATE TABLE confirms(test INTEGER REFERENCES tests,id INTEGER,draw INTEGER,
 packet_vote BLOB,repeat_window BLOB,repeat_either BLOB,consecutive BLOB,two_of_three BLOB,
 two_of_four BLOB,three_of_four BLOB,PRIMARY KEY(test,id,draw),
 FOREIGN KEY(id,draw) REFERENCES histories) WITHOUT ROWID;
CREATE VIEW results AS SELECT * FROM confirms JOIN tests USING(test)
 JOIN histories USING(id,draw) JOIN takes USING(id);
"""


def read(path):
    return closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True))


def packet_data(source,keys):
    rows=list(source.execute("""SELECT id,draw,j,receipt_s,status='used',speed_mps,
            reported_m-station_m,relative_s,primary_s,base_age_s,extra_s,aux_error_s,missing_draw
            FROM packets ORDER BY id,draw,j"""))
    if [x[:3] for x in rows]!=[(*k,j) for k in keys for j in range(N)]:
        raise ValueError('packet history gap')
    values=np.asarray([r[3:] for r in rows],float).reshape(len(keys),N,-1)
    return values.transpose(2,0,1)


def run(a,db,stop):
    db.executescript(DDL)
    with read(a.source) as source:
        parent={k:json.loads(v) for k,v in source.execute('SELECT * FROM meta')}
        owned=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (parent['study']!='rolling_study_v1' or parent['settings']['codes']!={str(k):v for k,v in CODES.items()}
                or any(owned[k]!=parent['hashes'][k] for k in
                       ('rolling_evidence','transition_clock','sparse_epochs','timing_hints'))):
            raise ValueError('earlier voting logic changed')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(parent)),
                        ('rules',json.dumps(RULES))])
        db.executemany('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                       source.execute('SELECT * FROM takes ORDER BY id'))
        db.executemany('INSERT INTO histories VALUES (?,?,?)',source.execute('SELECT * FROM histories'))
        keys=list(db.execute('SELECT id,draw FROM histories ORDER BY id,draw'))
        if len(keys)!=3840:
            raise ValueError('different experiment')
        t,ok,v,d,e,p,age,extra,z,u=packet_data(source,keys)
        ok=ok.astype(bool)
        elapsed=t[:,CHANGE:]-t[:,CHANGE,None]+.05
        late=np.arange(N)>=CHANGE
        for clock in CLOCKS:
            tag=marks(age,extra,z,u,p,clock)
            for event,m in (*plans(),('inside',-15),('inside',15)):
                stop()
                truth=int(np.sign(m)) if event=='onset' else 0
                idx=db.execute('INSERT INTO tests VALUES (NULL,?,?,?,?)',
                               (clock,event,m,truth)).lastrowid
                if event in ('inside','stable'):
                    x=rolling(d+late*m,v,ok,e,p,tag)
                    actions={k:x[:,:,j] for j,k in enumerate(INPUTS)}
                if event!='inside':
                    nr=source.execute('SELECT test FROM tests WHERE clock=? AND event=? AND shift_m=?',
                                      (clock,event,m)).fetchone()[0]
                    records=list(source.execute('SELECT * FROM actions WHERE test=? ORDER BY id,draw',(nr,)))
                    if [r[1:3] for r in records]!=keys:
                        raise ValueError('results no longer paired')
                    original={k:decode([r[3+j] for r in records]) for j,k in enumerate(INPUTS)}
                    if event=='stable' and any(not np.array_equal(actions[k],original[k]) for k in INPUTS):
                        raise ValueError('changed control votes')
                    actions=original
                decided={k:confirm(actions[stream],required,span)[0]
                        for k,(stream,required,span) in RULES.items()}
                current=actions['current_only']
                packed=[encode(x).tolist() for x in (current,*decided.values())]
                db.executemany('INSERT INTO confirms VALUES (?,?,?,?,?,?,?,?,?,?)',
                   ((idx,i,dw,*row) for (i,dw),row in zip(keys,zip(*packed,strict=True),strict=True)))
                ref=decided['consecutive']
                for rule,result in decided.items():
                    score=summary(result,truth,current,ref,elapsed)
                    before=int(np.sign(m)) if event=='recovery' else 0
                    ready=(result[:,:PRE]==before).any(1)
                    posthit=(result[:,PRE:]==truth).any(1)
                    yield dict(clock=clock,event=event,shift_m=m,method=rule,
                        prior_confirmed=int(ready.sum()),prior_and_correct=int((ready&posthit).sum()),**score)
            db.commit()
            print('Verified',clock,flush=True)
    if db.execute('SELECT count(*) FROM confirms').fetchone()!=(253440,):
        raise ValueError('incomplete comparison')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','output','csv'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('fresh output required')
    names=('distinct_study','distinct_reports','rolling_evidence','transition_clock','timing_hints',
           'sparse_epochs','frozen_pairs','anchor_comparison')
    files={k:Path(__file__).with_name(k+'.py') for k in names}
    out=[]
    create(a,'distinct_reports_v1',dict(files,source=a.source),lambda db,stop:out.extend(run(a,db,stop)))
    write(a.csv,out)
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
