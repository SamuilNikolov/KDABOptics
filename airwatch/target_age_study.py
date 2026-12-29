"""Test unshared packet age after leave-aircraft-out optical clock transfer."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

import numpy as np

from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .frozen_pairs import create
from .lag_motion import TRAIN
from .lag_pool_study import targets
from .lag_study import SIZE,paired,stat
from .target_age import DRAWS,METHODS,SEED,SHIFTS,STATUS,measure,schedules,simulate
from .turn_study import pack,unpack

DDL="""
CREATE TABLE schedule(id INTEGER,scenario TEXT,seed INTEGER,extra_s BLOB,reading_s BLOB,
 PRIMARY KEY(id,scenario)) WITHOUT ROWID;
CREATE TABLE reports(id INTEGER,scenario TEXT,path TEXT,shift TEXT,position BLOB,change BLOB,
 PRIMARY KEY(id,scenario,path,shift),FOREIGN KEY(id,scenario) REFERENCES schedule) WITHOUT ROWID;
CREATE TABLE outcomes(id INTEGER,scenario TEXT,path TEXT,shift TEXT,method TEXT,residual BLOB,status BLOB,
 PRIMARY KEY(id,scenario,path,shift,method),
 FOREIGN KEY(id,scenario,path,shift) REFERENCES reports) WITHOUT ROWID;
"""


def average(values,mask):
    result=np.where(mask[...,None],values,0.).sum(1)/np.maximum(1,mask.sum(1)[:,None])
    result[~mask.any(1)]=np.nan
    return result


def run(a,db,stop):
    db.executescript(DDL)
    with read(a.pool) as pool,read(a.source) as src,read(a.turns) as turns:
        prior={k:json.loads(v) for k,v in pool.execute('SELECT * FROM meta')}
        own=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (prior['study']!='lag_pool_v1' or prior['settings']['offset_ticks']!=5 or
                any(prior['hashes'][k]!=own[k] for k in ('turns','source','lag_pool_study',
                    'lag_study','lag_motion','lag_simulation','turn_study','anchor_comparison','frozen_pairs'))):
            raise ValueError('incompatible simulation')
        settings=dict(seed=SEED,methods=METHODS,shifts=SHIFTS,status=STATUS,
                      transfer=['pixel','joint','median'],tag_loss=.4,tag_noise_s=.05,
                      cases=list(schedules(0)),burst=[.3,.75])
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(prior)),
                                                       ('settings',json.dumps(settings))])
        for i in range(1,11):
            stop()
            raw=pool.execute("""SELECT ticks,status FROM calibration WHERE id=? AND
                    condition='pixel' AND method='joint' AND policy='median'""",(i,)).fetchone()
            common=np.where(unpack(raw[1],(SIZE,),'u1')==0,unpack(raw[0],(SIZE,),'<f8'),np.nan)
            j,e=src.execute('SELECT jitter_s,error FROM noise WHERE id=?',(i,)).fetchone()
            jitter=unpack(j,(DRAWS,12),'<f8')[:,TRAIN:]
            error=unpack(e,(DRAWS,12,2,2),'<f8')[:,TRAIN:,0]
            times=schedules(i)
            for k,(extra,reading) in times.items():
                db.execute('INSERT INTO schedule VALUES (?,?,?,?,?)',
                           (i,k,SEED+i,pack(extra,'<f8'),pack(reading,'<f8')))
            for path in ('turn','straight'):
                raw=(turns.execute('SELECT truth FROM turns WHERE id=?',(i,)) if path=='turn'
                     else src.execute('SELECT truth FROM straight WHERE id=?',(i,))).fetchone()[0]
                truth=unpack(raw,(161,2,3),'<f4' if path=='turn' else '<f8')
                x,panel=targets(src,turns,path,'pixel',i)
                for k,(extra,reading) in times.items():
                    adjustments=dict(common=np.zeros_like(extra),fallback=np.nan_to_num(reading),
                                     tag_only=reading,known_extra=extra)
                    for shift in SHIFTS:
                        key=i,k,path,shift
                        radio,delta=simulate(truth,extra,jitter,error,shift)
                        original,mask=panel[shift][:2]
                        if k=='same':
                            np.testing.assert_allclose(paired(radio),original,atol=1.e-8,rtol=0.)
                        db.execute('INSERT INTO reports VALUES (?,?,?,?,?,?)',
                                   (*key,pack(radio,'<f8'),pack(delta,'<f8')))
                        for method,adj in adjustments.items():
                            r,status=measure(x,paired(radio),mask,common,paired(adj))
                            if k=='same' and method=='common':
                                previous=pool.execute("""SELECT vector FROM estimates WHERE id=? AND path=?
                                  AND shift=? AND condition='pixel' AND method='joint' AND policy='median'""",
                                  (i,path,shift)).fetchone()[0]
                                np.testing.assert_allclose(average(r,status==0),unpack(previous,(SIZE,2)),
                                                           atol=1.e-5,rtol=1.e-7,equal_nan=True)
                            db.execute('INSERT INTO outcomes VALUES (?,?,?,?,?,?,?)',
                                       (*key,method,pack(r,'<f8'),pack(status,'u1')))
            db.commit()
    if db.execute('SELECT count(*) FROM outcomes').fetchone()!=(10*8*2*3*4,):
        raise ValueError('incomplete held-out replay')


def metrics(v,d,shift):
    ok=np.isfinite(v).all(1)
    alarm=np.linalg.norm(v,axis=1)>=20.
    opposite=alarm&((v*d).sum(1)<0)
    event=alarm&~opposite if SHIFTS[shift] else alarm
    return ok,event,opposite


def collect(db):
    for path in ('turn','straight'):
        for case in schedules(0):
            for shift in SHIFTS:
                for method in METHODS:
                    values=list(db.execute("""SELECT id,residual,status,change FROM outcomes
                       JOIN reports USING(id,scenario,path,shift) WHERE path=? AND scenario=?
                       AND shift=? AND method=? ORDER BY id""",(path,case,shift,method)))
                    if [i for i,*_ in values]!=list(range(1,11)):
                        raise ValueError('wrong group order')
                    r=np.concatenate([unpack(x,(SIZE,4,2),'<f8') for _,x,_,_ in values])
                    s=np.concatenate([unpack(x,(SIZE,4),'u1') for _,_,x,_ in values])
                    change=np.concatenate([paired(unpack(x,(DRAWS,4,2),'<f8')) for _,_,_,x in values])
                    v=average(r,s==0)
                    d=average(change,s==0)
                    ok,event,opposite=metrics(v,d,shift)
                    if method=='common':
                        supported,reference=ok,event
                    common=ok&supported
                    error=np.linalg.norm(v[ok]-d[ok],axis=1)
                    yield dict(path=path,scenario=case,shift=shift,method=method,
                        scheduled=len(ok),available=int(ok.sum()),event=int(event.sum()),
                        reverse=int(opposite.sum()),mae_m=stat(error),p95_m=stat(error,.95),
                        matched=int(common.sum()),paired_reference=int((reference&common).sum()),
                        paired_event=int((event&common).sum()),new_event=int((event&~reference).sum()),
                        lost_event=int((reference&~event).sum()),lost_support=int((supported&~ok).sum()),
                        **{'packets_'+k:int((s==n).sum()) for n,k in enumerate(STATUS)})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('pool','source','turns','output','csv'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new outputs required')
    files=dict(pool=a.pool,source=a.source,turns=a.turns)
    for k in ('target_age','target_age_study','lag_pool_study','lag_study','lag_motion',
              'lag_simulation','turn_study','anchor_comparison','frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    create(a,'target_age_v1',files,lambda db,stop:run(a,db,stop))
    with read(a.output) as db:
        write(a.csv,list(collect(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
