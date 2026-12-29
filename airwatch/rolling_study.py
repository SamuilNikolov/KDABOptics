"""Causal onset and return on 13 consecutive report opportunities per KDAB draw."""
import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import numpy as np

from .analysis_export import optional
from .frozen_pairs import create
from .moving_audit import px,Q
from .receipt_clock import asof
from .rolling_evidence import (CHANGE,CLOCKS,CODES,N,PRE,RULES,WINDOW,encode,marks,
                               plans,rolling)

SEED=458081
DRAWS=256
DDL="""
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,source TEXT UNIQUE,first_slot INTEGER);
CREATE TABLE histories(id INTEGER REFERENCES takes,draw INTEGER,offset_s REAL,
 PRIMARY KEY(id,draw)) WITHOUT ROWID;
CREATE TABLE packets(id INTEGER,draw INTEGER,j INTEGER,receipt_s REAL,kept INTEGER,base_age_s REAL,
 extra_s REAL,position_epoch_s REAL,primary_s REAL,aux_error_s REAL,missing_draw REAL,
 noise_m REAL,reported_m REAL,tick INTEGER,completion_s REAL,relative_s REAL,
 station_m REAL,speed_mps REAL,status TEXT,PRIMARY KEY(id,draw,j),
 FOREIGN KEY(id,draw) REFERENCES histories) WITHOUT ROWID;
CREATE TABLE tests(test INTEGER PRIMARY KEY,clock TEXT,event TEXT,shift_m INTEGER,
 UNIQUE(clock,event,shift_m));
CREATE TABLE actions(test INTEGER REFERENCES tests,id INTEGER,draw INTEGER,
 agree2 BLOB,current_only BLOB,confirm BLOB,adjacent BLOB,either BLOB,recent BLOB,
 PRIMARY KEY(test,id,draw),FOREIGN KEY(id,draw) REFERENCES histories) WITHOUT ROWID;
CREATE VIEW responses AS SELECT * FROM actions JOIN tests USING(test)
 JOIN histories USING(id,draw) JOIN takes USING(id);
"""


def randomize():
    # Common draws including the clock noise and spatial error for every source.
    rng=np.random.default_rng(SEED)
    shape=(DRAWS,N)
    t=np.arange(N)+2.+rng.uniform(-.008,.008,shape)
    age=rng.uniform(0.,.8,shape)
    primary=age+rng.uniform(-.05,.05,shape)
    aux=rng.uniform(-.05,.05,shape)
    missing=rng.random(shape)
    keep=rng.random(shape)>=.15
    offset=rng.uniform(-.02,.02,(DRAWS,1))
    noise=rng.normal(0.,3.,shape)
    for j in range(1,N):
        rho=.9**((t[:,j]-t[:,j-1])/.2)
        noise[:,j]=rho*noise[:,j-1]+np.sqrt(1.-rho*rho)*noise[:,j]
    return t,age,primary,aux,missing,keep,offset,noise


def replay(db,src,costs,take,tests,stop):
    i,_,_,config,_,_,actor,t0,_,sha,_=take
    db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?,?,?)',take)
    t,age,primary,aux,missing,keep,offset,noise=randomize()
    extra=np.broadcast_to(.5*(np.arange(N)>=CHANGE),age.shape)
    db.executemany('INSERT INTO histories VALUES (?,?,?)',((i,d,float(o)) for d,o in enumerate(offset[:,0])))
    raw=list(src.execute("""SELECT tick,t_s,e,north,up,ve,vn,vu FROM epochs
                      WHERE id=? AND method='cap4' ORDER BY tick""",(i,)))
    if [r[:2] for r in raw]!=list(enumerate(Q)):
        raise ValueError('different query schedule')
    states=np.array([r[2:] for r in raw],float).reshape(-1,2,3)
    done=dict(costs.execute("SELECT slot,finish_s FROM measured WHERE sha=? AND queue='one'",(sha,)))
    finish=np.array([done.get(round(x*30.),np.nan) for x in Q])
    if (np.isfinite(states).all((1,2))&~np.isfinite(finish)).any():
        raise ValueError('missing wall time')
    match=asof(t,Q,finish,offset,'wait50')
    samples=states[match.tick].copy()
    samples[match.tick<0]=np.nan
    axis=px.pair.basis()[0]
    camera=samples[:,:,0]@axis
    speed=samples[:,:,1]@axis
    known=np.isfinite(samples).all((2,3))
    ok=keep&known&(speed>=8.)
    _,start,aircraft,point,_=px.reference(config)
    if (start,aircraft)!=(t0,actor):
        raise ValueError('different simulated reference')
    epoch=t-age-extra
    report=(point(start+epoch.ravel())@axis).reshape(t.shape)+noise
    def status(d,j):
        if not keep[d,j]:
            return 'lost'
        if match.tick[d,j]<0:
            return 'no_recent_frame'
        if not known[d,j]:
            return 'no_fit'
        return 'slow' if speed[d,j]<8 else 'used'
    db.executemany('INSERT INTO packets VALUES ('+','.join(['?']*19)+')',
        ((i,d,j,float(t[d,j]),int(keep[d,j]),float(age[d,j]),float(extra[d,j]),float(epoch[d,j]),
          float(primary[d,j]),float(aux[d,j]),float(missing[d,j]),float(noise[d,j]),float(report[d,j]),
          int(match.tick[d,j]) if match.tick[d,j]>=0 else None,optional(match.completion_s[d,j]),
          optional(match.observed_s[d,j]),optional(camera[d,j]),optional(speed[d,j]),status(d,j))
         for d,j in np.ndindex(t.shape)))
    late=np.arange(N)>=CHANGE
    for clock in CLOCKS:
        stop()
        tag=marks(age,extra,aux,missing,primary,clock)
        for event,m in plans():
            shift=m*(~late if event=='recovery' else late)
            result=rolling(report-camera+shift,speed,ok,match.observed_s,primary,tag)
            vectors=[encode(result[:,:,j]).tolist() for j in range(len(RULES))]
            test=tests[clock,event,m]
            db.executemany('INSERT INTO actions VALUES (?,?,?,?,?,?,?,?,?)',
                           ((test,i,d,*r) for d,r in enumerate(zip(*vectors,strict=True))))


def run(a,db,stop):
    db.executescript(DDL)
    def read(path):
        return closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True))
    with read(a.source) as src,read(a.costs) as costs:
        def meta(handle):
            return {k:json.loads(v) for k,v in handle.execute('SELECT * FROM meta')}
        first,second=meta(src),meta(costs)
        hashes=meta(db)['hashes']
        if (first['study']!='rotating_anchor_v1' or second['study']!='paced_stereo_audit_v1'
                or first['hashes']['source']!=second['hashes']['source']
                or costs.execute("SELECT sum(changed_a+changed_b),count(*) FROM measured").fetchone()!=(0,14338)
                or costs.execute("SELECT sum(changed) FROM optical").fetchone()!=(0,)
                or any(first['hashes'][k]!=hashes[k] for k in ('moving_audit','flight'))):
            raise ValueError('inputs changed')
        info=dict(seed=SEED,draws=DRAWS,epochs=N,pre=PRE,window=WINDOW,change_index=CHANGE,
                  rules=RULES,codes=CODES,clocks=CLOCKS,queue='one',wait_ms=50,method='cap4',
                  threshold_m=20,speed_floor_mps=8,hidden_age_s=.5,axis=px.pair.basis()[0].tolist())
        db.executemany('INSERT INTO meta VALUES (?,?)',[('settings',json.dumps(info)),
                       ('optics',json.dumps(first)),('timing',json.dumps(second))])
        tests={(c,event,m):db.execute('INSERT INTO tests VALUES (NULL,?,?,?)',(c,event,m)).lastrowid
               for c in CLOCKS for event,m in plans()}
        for n,take in enumerate(src.execute('SELECT * FROM takes ORDER BY id'),1):
            stop()
            replay(db,src,costs,take,tests,stop)
            db.commit()
            print('Replayed',n,'of 15',flush=True)
    for table,n in [('takes',15),('packets',15*DRAWS*N),('actions',15*DRAWS*len(tests))]:
        if db.execute('SELECT count(*) FROM '+table).fetchone()!=(n,):
            raise ValueError('missing '+table)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','costs','output'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    names=('rolling_evidence','rolling_study','transition_clock','sparse_epochs','timing_hints',
           'receipt_clock','moving_audit','analysis_export','frozen_pairs','pixel_audit')
    files={k:Path(__file__).with_name(k+'.py') for k in names}
    files.update(source=a.source,costs=a.costs,flight=Path(__file__).resolve().parents[1]/'flight.py')
    create(a,'rolling_study_v1',files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
