"""Can 1 Hz time offsets be estimated without absorbing a fixed horizontal shift?"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

import numpy as np

from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .frozen_pairs import create
from .lag_motion import (METHODS,RECEIPTS,SCATTER,SIGMA_M,SIGMA_V,STATUS,TICKS,TRAIN,
                         align,evaluate)
from .lag_simulation import CASES,DRAWS,FITS,OFFSETS,SEED,SHIFTS,VIEW,randomize,reports,straight
from .turn_study import N,SLOTS,T,pack,unpack

ARMS=('unaligned',*METHODS,'known_offset')
SIZE=N*DRAWS
DDL="""
CREATE TABLE noise(id INTEGER PRIMARY KEY,seed INTEGER,jitter_s BLOB,kept BLOB,error BLOB);
CREATE TABLE straight(id INTEGER PRIMARY KEY REFERENCES noise,truth BLOB,points BLOB,reason BLOB);
CREATE TABLE controls(id INTEGER REFERENCES straight,fit TEXT,state BLOB,status BLOB,
 PRIMARY KEY(id,fit)) WITHOUT ROWID;
CREATE TABLE radio(id INTEGER REFERENCES noise,path TEXT,offset_ticks INTEGER,shift TEXT,
 observed BLOB,perturbation BLOB,PRIMARY KEY(id,path,offset_ticks,shift)) WITHOUT ROWID;
CREATE TABLE trials(id INTEGER,path TEXT,offset_ticks INTEGER,shift TEXT,condition TEXT,fit TEXT,
 used BLOB,status BLOB,spread BLOB,choices BLOB,estimate BLOB,target BLOB,
 PRIMARY KEY(id,path,offset_ticks,shift,condition,fit),
 FOREIGN KEY(id,path,offset_ticks,shift) REFERENCES radio) WITHOUT ROWID;
"""


def paired(x):
    return np.broadcast_to(x[None],(N,*x.shape)).reshape(SIZE,*x.shape[1:])


def trial(db,key,condition,method,x,radio,perturbation,kept):
    obs=paired(radio)
    mask=paired(kept)
    timing=align(x,obs[:,:TRAIN],mask[:,:TRAIN])
    held,status,vectors=evaluate(x,obs[:,TRAIN:],mask[:,TRAIN:],timing,key[2])
    delta=paired(perturbation[:,TRAIN:,0])
    target=(held[...,None]*delta).sum(1)/np.maximum(held.sum(1,keepdims=True),1)
    target[~held.any(1)]=np.nan
    if (not np.array_equal(np.isfinite(vectors[:,1:-1]).all((1,2)),status==0)
            or not np.array_equal(np.isfinite(vectors[:,0]).all(1),held.any(1))):
        raise ValueError('incorrect estimate availability')
    used=np.column_stack((timing.eligible,held))
    db.execute('INSERT INTO trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
        (*key,condition,method,pack(used,'u1'),pack(status,'u1'),pack(timing.spread),
         pack(timing.choice,'i1'),pack(vectors),pack(target)))


def run(a,db,stop):
    db.executescript(DDL)
    with read(a.source) as src:
        prior={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
        own=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (prior['study']!='turn_study_v1' or prior['settings']['slots']!=SLOTS.tolist()
                or prior['settings']['times_s']!=T.tolist() or prior['settings']['draws']!=N
                or any(prior['hashes'][k]!=own[k] for k in
                       ('turn_study','turn_fit','pair_motion','anchor_comparison','frozen_pairs','optics'))):
            raise ValueError('different turn geometry or motion fit')
        settings=dict(cases=CASES,view=VIEW,methods=FITS,seed=SEED,draws=DRAWS,offsets=OFFSETS,
            shifts=SHIFTS,arms=ARMS,methods_blind=METHODS,status=STATUS,search=TICKS.tolist(),
            train=TRAIN,receipts=RECEIPTS.tolist(),scatter_mps=SCATTER,
            sigma_m=SIGMA_M,sigma_mps=SIGMA_V,jitter_s=.05,loss=.15,rho=.9**5)
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(prior)),
                                                       ('settings',json.dumps(settings))])
        for i,seed,raw,cameras in src.execute('SELECT id,seed,truth,cameras FROM turns ORDER BY id'):
            stop()
            jitter,kept,error=randomize(i)
            db.execute('INSERT INTO noise VALUES (?,?,?,?,?)',
                       (i,SEED+i,pack(jitter,'<f8'),pack(kept,'u1'),pack(error,'<f8')))
            truth=unpack(raw,(len(SLOTS),2,3))
            line,points,reason,controls=straight(truth,json.loads(cameras),seed)
            db.execute('INSERT INTO straight VALUES (?,?,?,?)',
                       (i,pack(line,'<f8'),pack(points),pack(reason,'u1')))
            states={}
            for method,result in controls.items():
                encoded=pack(result.state)
                db.execute('INSERT INTO controls VALUES (?,?,?,?)',
                           (i,method,encoded,pack(result.status,'u1')))
                for path,condition in CASES:
                    if path=='turn':
                        value=src.execute("""SELECT state FROM trials WHERE id=? AND view=?
                                AND condition=? AND method=?""",(i,VIEW,condition,method)).fetchone()[0]
                    else:
                        value=encoded
                    x=unpack(value,(N,len(SLOTS),2,3))[...,:2].astype(float)
                    states[path,condition,method]=np.repeat(x,DRAWS,axis=0)
            for path,actual in [('turn',truth),('straight',line)]:
                for offset in OFFSETS:
                    stop()
                    for shift in SHIFTS:
                        key=i,path,offset,shift
                        obs,delta=reports(actual,offset,shift,jitter,error)
                        db.execute('INSERT INTO radio VALUES (?,?,?,?,?,?)',
                                   (*key,pack(obs,'<f8'),pack(delta,'<f8')))
                        for (kind,condition,method),x in states.items():
                            if kind==path:
                                trial(db,key,condition,method,x,obs,delta,kept)
            db.commit()
            print('Verified geometry',i,flush=True)
    if db.execute('SELECT count(*) FROM trials').fetchone()!=(10*len(CASES)*len(FITS)*len(OFFSETS)*len(SHIFTS),):
        raise ValueError('incomplete trials')


def stat(x,q=None):
    if not len(x):
        return None
    return round(float(np.mean(x) if q is None else np.quantile(x,q)),5)


def collect(db):
    for path,condition in CASES:
        for fit in FITS:
            for offset in OFFSETS:
                for shift in SHIFTS:
                    entries=list(db.execute("""SELECT id,status,choices,estimate,target FROM trials
                      WHERE path=? AND condition=? AND fit=? AND offset_ticks=? AND shift=? ORDER BY id""",
                      (path,condition,fit,offset,shift)))
                    if [r[0] for r in entries]!=list(range(1,11)):
                        raise ValueError('unmatched controls')
                    def merge(j,shape,dtype='<f4'):
                        return np.concatenate([unpack(r[j],(SIZE,*shape),dtype) for r in entries])
                    status=merge(1,(),'u1')
                    chosen=merge(2,(len(METHODS),),'i1')
                    est=merge(3,(len(ARMS),2)).astype(float)
                    actual=merge(4,(2,)).astype(float)
                    matched=status==0
                    common=dict(path=path,condition=condition,fit=fit,offset_s=offset/10.,
                                shift=shift,geometries=10,scheduled=len(status),
                                **{k:int((status==j).sum()) for j,k in enumerate(STATUS)})
                    available=np.isfinite(actual).all(1)
                    for j,arm in enumerate(ARMS):
                        x=est[matched,j]
                        target=actual[matched]
                        if arm in METHODS:
                            idx=chosen[matched,j-1]
                            if (idx<0).any():
                                raise ValueError('missing offset selection')
                            lag=TICKS[idx]
                        else:
                            lag=np.full(len(x),0 if j==0 else offset)
                        err=np.linalg.norm(x-target,axis=1)
                        alarm=np.linalg.norm(x,axis=1)>=20.
                        lead=((x*target).sum(1)<0)&alarm
                        yield dict(**common,method=arm,holdout_available=int(available.sum()),
                            lag_mae_s=stat(np.abs(lag-offset)/10.),lag_bias_s=stat((lag-offset)/10.),
                            lag_within_100ms=int((np.abs(lag-offset)<=1).sum()),
                            vector_mae_m=stat(err),vector_p95_m=stat(err,.95),
                            within_5m=int((err<=5).sum()),outside_20m=int(alarm.sum()),
                            opposite=int(lead.sum()),correct_side=int((alarm&~lead).sum()) if SHIFTS[shift] else None)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source','output','csv'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new output paths required')
    files=dict(source=a.source,optics=Path(__file__).resolve().parents[1]/'optics.py')
    for k in ('lag_study','lag_motion','lag_simulation','turn_study','turn_fit','pair_motion',
              'anchor_comparison','frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    create(a,'lag_motion_v1',files,lambda db,stop:run(a,db,stop))
    with read(a.output) as db:
        write(a.csv,list(collect(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
