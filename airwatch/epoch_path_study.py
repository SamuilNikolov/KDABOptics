"""Separate old-position alignment from receipt-time projection on matching reports."""
import argparse
from contextlib import closing
from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import numpy as np

from .epoch_path import lookup,project
from .frozen_pairs import create
from .moving_audit import px,Q
from .rolling_evidence import CHANGE,N,marks

CLOCKS=('verified','primary','sparse','shared')
METHODS=('project','path')
DDL="""
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,source TEXT UNIQUE,first_slot INTEGER);
CREATE TABLE reports(id INTEGER REFERENCES takes,draw INTEGER,j INTEGER,receipt_s REAL,
 original TEXT,truth_e REAL,truth_n REAL,truth_up REAL,true_speed_mps REAL,
 report_m REAL,noise_m REAL,PRIMARY KEY(id,draw,j)) WITHOUT ROWID;
CREATE TABLE estimates(id INTEGER,clock TEXT,method TEXT,draw INTEGER,j INTEGER,age_s REAL,
 half_width_s REAL,first_tick INTEGER,last_tick INTEGER,status TEXT,along_m REAL,across_m REAL,
 vertical_m REAL,speed_mps REAL,low_m REAL,high_m REAL,PRIMARY KEY(id,clock,method,draw,j),
 FOREIGN KEY(id,draw,j) REFERENCES reports) WITHOUT ROWID;
CREATE VIEW results AS SELECT * FROM estimates JOIN reports USING(id,draw,j) JOIN takes USING(id);
"""


def read(path):
    return closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True))


def save(db,i,draw,clock,method,solution,age,width,truth,true_v,report,axis):
    across=np.array([-axis[1],axis[0],0.])
    err=solution.state[:,0]-truth
    velocity=solution.state[:,1]@axis-true_v
    residuals=report[:,None]-solution.bounds[:,::-1]
    metrics=np.column_stack((err@axis,err@across,err[:,2],velocity,residuals))
    valid=solution.status=='used'
    if not np.isfinite(metrics[valid]).all() or np.any(residuals[valid,0]>residuals[valid,1]):
        raise ValueError('missing values on supported reports')
    for k in range(N-CHANGE):
        values=metrics[k].tolist() if valid[k] else [None]*6
        db.execute("INSERT INTO estimates VALUES ("+','.join(['?']*16)+")",
            (i,clock,method,draw,k+CHANGE,float(age[k]),float(width[k]),
             *[int(x[k]) if x[k]>=0 else None for x in (solution.first,solution.last)],
             str(solution.status[k]),*values))


def process(db,src,opt,cost,take,stop):
    i,_,_,config,_,_,target,start,_,sha,_=take
    db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?,?,?)',take)
    _,t0,actor,point,_=px.reference(config)
    if (t0,actor)!=(start,target):
        raise ValueError('scorer mismatch')
    axis=px.pair.basis()[0]
    data=list(opt.execute("""SELECT tick,t_s,e,north,up,ve,vn,vu FROM epochs WHERE id=?
                     AND method='cap4' ORDER BY tick""",(i,)))
    if [r[:2] for r in data]!=list(enumerate(Q)):
        raise ValueError('query schedule changed')
    states=np.asarray([r[2:] for r in data],float).reshape(-1,2,3)
    done=dict(cost.execute("SELECT slot,finish_s FROM measured WHERE queue='one' AND sha=?",(sha,)))
    finish=np.array([done.get(round(t*30),np.nan) for t in Q])
    packets=list(src.execute("""SELECT draw,j,receipt_s,base_age_s,extra_s,primary_s,aux_error_s,
           missing_draw,position_epoch_s,reported_m,noise_m,tick,status FROM packets
           WHERE id=? AND j>=? ORDER BY draw,j""",(i,CHANGE)))
    if [r[:2] for r in packets]!=[(d,j) for d in range(256) for j in range(CHANGE,N)]:
        raise ValueError('missing packet')
    values=np.asarray([r[2:-1] for r in packets],float).reshape(256,N-CHANGE,-1)
    status=np.array([r[-1] for r in packets]).reshape(256,N-CHANGE)
    t,base,extra,p,z,u,epoch,report,noise,ticks=values.transpose(2,0,1)
    ticks=np.nan_to_num(ticks,nan=-1.).astype(int)
    pos=point(start+epoch.ravel()).reshape(256,N-CHANGE,3)
    true_v=(point(start+epoch.ravel()+.05)-point(start+epoch.ravel()-.05)).reshape(pos.shape)@axis/.1
    np.testing.assert_allclose(pos@axis+noise,report,atol=1.e-7,rtol=0.)
    db.executemany("INSERT INTO reports VALUES (?,?,?,?,?,?,?,?,?,?,?)",
       ((i,d,k+CHANGE,float(t[d,k]),str(status[d,k]),*pos[d,k].tolist(),float(true_v[d,k]),
         float(report[d,k]),float(noise[d,k])) for d,k in np.ndindex(t.shape)))
    offsets=dict(src.execute('SELECT draw,offset_s FROM histories WHERE id=?',(i,)))
    for clock in CLOCKS:
        stop()
        tag=marks(base,extra,z,u,p,clock)
        ages=np.where(np.isfinite(tag),tag,p+.5)
        width=np.where(np.isfinite(tag),.07,.57)
        for d in range(256):
            if d%64==0:
                stop()
            recorded=Q+offsets[d]
            primary=project(recorded,t[d],ages[d],width[d],ticks[d],states,axis,status[d])
            past=lookup(recorded,t[d],ages[d],width[d],finish,states,axis)
            past=replace(past,status=np.where(status[d]=='lost','lost',past.status))
            for method,estimate in zip(METHODS,(primary,past),strict=True):
                save(db,i,d,clock,method,estimate,ages[d],width[d],pos[d],true_v[d],report[d],axis)


def run(a,db,stop):
    db.executescript(DDL)
    with read(a.source) as src,read(a.optics) as opt,read(a.costs) as cost:
        meta={k:json.loads(v) for k,v in src.execute("SELECT * FROM meta")}
        own=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (meta['study']!='rolling_study_v1' or own['optics']!=meta['hashes']['source']
               or any(own[k]!=meta['hashes'][k] for k in
                      ('costs','flight','rolling_evidence','moving_audit','pixel_audit'))):
            raise ValueError('different optics or schedule')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(meta)),
                 ('rules',json.dumps(dict(methods=METHODS,clocks=CLOCKS,epoch_start=CHANGE)))])
        for i,take in enumerate(src.execute('SELECT * FROM takes ORDER BY id'),1):
            stop()
            process(db,src,opt,cost,take,stop)
            db.commit()
            print('Rechecked',i,'of 15',flush=True)
        if db.execute('SELECT count(*) FROM estimates').fetchone()!=(15*256*7*8,):
            raise ValueError('incomplete estimates')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','optics','costs','output'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    files={k:getattr(a,k) for k in ('source','optics','costs')}
    for k in ('epoch_path','epoch_path_study','rolling_evidence','pixel_audit','moving_audit','frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    files['flight']=Path(__file__).resolve().parents[1]/'flight.py'
    create(a,'epoch_path_v1',files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
