"""Bound corrections to individual triangulated observations before the causal fit."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import numpy as np

from .anchor_comparison import summarize,write
from .anchor_study import inputs,optional,px,Q,smooth
from .frozen_pairs import create
from .queue_deadlines import compare

LIMITS={'cap1':1.,'cap2':2.,'cap4':4.}
RULES=('anchor','offset','half',*LIMITS)
DDL="""
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,source TEXT,first_slot INTEGER,UNIQUE(cohort,take_id));
CREATE TABLE motion(id INTEGER REFERENCES takes,slot INTEGER,x REAL,y REAL,z REAL,
 dx REAL,dy REAL,dz REAL,norm_m REAL,PRIMARY KEY(id,slot)) WITHOUT ROWID;
CREATE TABLE epochs(id INTEGER REFERENCES takes,method TEXT,tick INTEGER,t_s REAL,status TEXT,n INTEGER,
 e REAL,north REAL,up REAL,ve REAL,vn REAL,vu REAL,along_m REAL,vertical_m REAL,speed_mps REAL,
 PRIMARY KEY(id,method,tick)) WITHOUT ROWID;
CREATE TABLE draws(id INTEGER REFERENCES takes,method TEXT,draw INTEGER,early INTEGER,late INTEGER,
 low_m REAL,high_m REAL,control TEXT,minus40 TEXT,plus40 TEXT,
 PRIMARY KEY(id,method,draw)) WITHOUT ROWID;
CREATE VIEW optical AS SELECT * FROM epochs JOIN takes USING(id);
CREATE VIEW radio AS SELECT * FROM draws JOIN takes USING(id);
"""


def apply(raw,adjusted,rule):
    """Per-frame bound, independent of the aircraft identity and of report data."""
    if (raw.shape!=adjusted.shape or raw.ndim!=2 or raw.shape[1]!=3
            or not np.isfinite(raw).all() or not np.isfinite(adjusted).all()):
        raise ValueError('expected aligned finite positions')
    if rule=='anchor':
        return raw
    if rule=='offset':
        return adjusted
    if rule=='half':
        return .5*(raw+adjusted)
    if rule not in LIMITS:
        raise ValueError('unknown bound')
    delta=adjusted-raw
    distance=np.linalg.norm(delta,axis=1)
    ratio=LIMITS[rule]/np.maximum(LIMITS[rule],distance)
    return raw+ratio[:,None]*delta


def triangulate(reference,idx,lenses,slots,rule):
    rows=list(reference.execute("""SELECT slot,valid,ax,ay,bx,by_ FROM rays
                           WHERE id=? AND method=? ORDER BY slot""",(idx,rule)))
    if not rows:
        if len(slots):
            raise ValueError('missing observations')
        return np.empty((0,3))
    data=np.asarray(rows,float)
    if not np.array_equal(slots,data[:,0]) or not np.all(data[:,1]==1):
        raise ValueError('requires valid paired points')
    a,b=lenses
    u,va=a.rays(data[:,2:4])
    v,vb=b.rays(data[:,4:6])
    tri=px.pair.intersect(a.eye,u,b.eye,v)
    if not (tri.valid&va&vb).all():
        raise ValueError('ray validity changed')
    return tri.midpoint


def verify(reference,idx,rule,x,draws):
    before=np.asarray(reference.execute("""SELECT e,north,up,ve,vn,vu FROM epochs
       WHERE id=? AND method=? ORDER BY tick""",(idx,rule)).fetchall(),float)
    np.testing.assert_allclose(x,before.reshape(-1,2,3),atol=1.e-6,rtol=0,equal_nan=True)
    earlier=reference.execute("""SELECT draw,early,late,low_m,high_m,control,minus40,plus40
                   FROM draws WHERE id=? AND method=? ORDER BY draw""",(idx,rule))
    for a,b in zip(earlier,draws,strict=True):
        if a[:3]!=b[:3] or a[5:]!=b[5:] or (a[3] is None)!=(b[3] is None):
            raise ValueError('eligibility or direction mismatch')
        if a[3] is not None and max(abs(a[j]-b[j]) for j in (3,4))>1.e-6:
            raise ValueError('different interval')


def process(archive,reference,db,take):
    idx=take['id']
    db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?,?,?)',
               tuple(take[k] for k in ('id','cohort','take_id','config','sky','profile',
                       'aircraft','start_s','seed','source','first_slot')))
    lenses=[]
    for eye in (0,1):
        lens,s,_,_,flags=inputs(archive,take,eye)
        if not flags.all() or eye==1 and not np.array_equal(s,slots):
            raise ValueError('assumes verified original pairs')
        slots=s
        lenses.append(lens)
    base,adjusted=(triangulate(reference,idx,lenses,slots,method) for method in ('anchor','offset'))
    delta=adjusted-base
    db.executemany('INSERT INTO motion VALUES (?,?,?,?,?,?,?,?,?)',
            ((idx,int(s),*map(float,p),*map(float,d),float(np.linalg.norm(d)))
             for s,p,d in zip(slots,base,delta,strict=True)))
    available={s for s, in archive.execute("SELECT slot FROM slots WHERE id=? AND status!='no_image'",(idx,))}
    _,start,actor,point,truth=px.reference(take['config'])
    axis=px.pair.basis()[0]
    def pos(t):
        return point(t+start)
    valid=np.ones(len(slots),bool)
    for method in RULES:
        points=apply(base,adjusted,method)
        x,status=smooth(slots,points,valid,available,take['first_slot'])
        rows=[]
        for tick,((reason,n),t) in enumerate(zip(status,Q,strict=True)):
            p,v=x[tick]
            err=p-truth[0][tick]
            values=(*p,*v,err@axis,err[2],(v-truth[1][tick])@axis)
            rows.append((idx,method,tick,float(t),reason,n,*map(optional,values)))
        db.executemany('INSERT INTO epochs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',rows)
        draws=list(compare((x,np.zeros(len(Q),bool),None),actor,pos,axis))
        if method in ('anchor','offset'):
            verify(reference,idx,method,x,draws)
        db.executemany('INSERT INTO draws VALUES (?,?,?,?,?,?,?,?,?,?)',
                       ((idx,method,*r) for r in draws))


def run(a,db,stop):
    db.executescript(DDL)
    archive=sqlite3.connect(a.pairs.resolve().as_uri()+'?mode=ro',uri=True)
    archive.row_factory=sqlite3.Row
    reference=sqlite3.connect(a.study.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        info={k:json.loads(v) for k,v in reference.execute('SELECT * FROM meta')}
        hashes=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if info['study']!='anchor_study_v1' or any(info['hashes'][k]!=hashes[k]
                for k in ('pairs','flight','optics','pair_motion','queue_deadlines','stereo_stream')):
            raise ValueError('different source')
        db.execute("INSERT INTO meta VALUES ('study_metadata',?)",(json.dumps(info),))
        db.execute("INSERT INTO meta VALUES ('rules',?)",(json.dumps(dict(methods=RULES,limits_m=LIMITS)),))
        takes=list(archive.execute('SELECT * FROM takes ORDER BY id'))
        if len(takes)!=110:
            raise ValueError('incomplete input')
        for i,take in enumerate(takes,1):
            stop()
            process(archive,reference,db,take)
            if i%10==0:
                db.commit()
                print('Checked',i,'of 110',flush=True)
    finally:
        archive.close()
        reference.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('pairs','study','output','summary'):
        p.add_argument(name,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    if a.summary.exists() or a.summary.suffix!='.csv':
        p.error('fresh CSV required')
    files=dict(pairs=a.pairs,study=a.study,code=Path(__file__))
    for key in ('anchor_comparison','anchor_study','frozen_pairs','stereo_stream','pair_motion',
                'queue_deadlines','absolute_gap','persistent_trials','moving_audit','pixel_audit'):
        files[key]=Path(__file__).with_name(key+'.py')
    for key in ('flight','optics'):
        files[key]=Path(__file__).resolve().parents[1]/(key+'.py')
    create(a,'bounded_anchor_v1',files,lambda db,stop:run(a,db,stop))
    db=sqlite3.connect(a.output.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        results=list(summarize(db,RULES))
    finally:
        db.close()
    if len(results)!=264:
        raise ValueError('incomplete report')
    write(a.summary,results)


if __name__=='__main__':
    main()
