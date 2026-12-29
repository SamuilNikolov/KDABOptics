"""Held-aircraft-out common clock transfer on KDAB turn and straight-line controls."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

import numpy as np

from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .frozen_pairs import create
from .lag_motion import METHODS,TICKS,TRAIN
from .lag_pool import POLICIES,STATUS,estimate,pool
from .lag_simulation import CASES,DRAWS,SHIFTS,VIEW
from .lag_study import SIZE,paired,stat
from .turn_study import N,pack,unpack

OFFSET=5
FIT='curve4'
DDL="""
CREATE TABLE calibration(id INTEGER,condition TEXT,method TEXT,policy TEXT,donors TEXT,
 group_ticks BLOB,ticks BLOB,status BLOB,PRIMARY KEY(id,condition,method,policy)) WITHOUT ROWID;
CREATE TABLE estimates(id INTEGER,condition TEXT,method TEXT,policy TEXT,path TEXT,
 shift TEXT,vector BLOB,status BLOB,PRIMARY KEY(id,condition,method,policy,path,shift),
 FOREIGN KEY(id,condition,method,policy) REFERENCES calibration) WITHOUT ROWID;
"""


def choices(src,condition,shift):
    rows=src.execute("""SELECT id,choices FROM trials WHERE path='turn' AND
          offset_ticks=? AND shift=? AND condition=? AND fit=?""",(OFFSET,shift,condition,FIT))
    return {i:unpack(v,(SIZE,len(METHODS)),'i1') for i,v in rows}


def targets(src,turns,path,condition,i):
    if path=='turn':
        b=turns.execute("""SELECT state FROM trials WHERE id=? AND condition=? AND method=?
                              AND view=?""",(i,condition,FIT,VIEW)).fetchone()[0]
    else:
        b=src.execute('SELECT state FROM controls WHERE id=? AND fit=?',(i,FIT)).fetchone()[0]
    state=np.repeat(unpack(b,(N,161,2,3))[:,:,0,:2].astype(float),DRAWS,axis=0)
    inputs={}
    for shift,radio,used,status,est,target in src.execute("""SELECT shift,observed,used,status,estimate,target
        FROM trials JOIN radio USING(id,path,offset_ticks,shift) WHERE id=? AND condition=? AND fit=?
        AND path=? AND offset_ticks=?""",(i,condition,FIT,path,OFFSET)):
        mask=unpack(used,(SIZE,12),'u1')[:,TRAIN:].astype(bool)
        packet=paired(unpack(radio,(DRAWS,12,2,2),'<f8')[:,TRAIN:,0])
        inputs[shift]=(packet,mask,unpack(status,(SIZE,),'u1')==0,
                       unpack(est,(SIZE,5,2)),unpack(target,(SIZE,2)))
    if set(inputs)!=set(SHIFTS):
        raise ValueError('incomplete targets')
    return state,inputs


def score(records,shift):
    ticks,status,v,old,truth,own=map(np.concatenate,zip(*records,strict=True))
    usable=status==0
    common=usable&own
    detail=dict(scheduled=len(usable),**{name:int((status==j).sum()) for j,name in enumerate(STATUS)},
                matched=int(common.sum()),extra=int((usable&~own).sum()),lost=int((own&~usable).sum()))
    def measures(label,x,mask):
        e=np.linalg.norm(x[mask]-truth[mask],axis=1)
        alarm=np.linalg.norm(x[mask],axis=1)>=20.
        reverse=alarm&((x[mask]*truth[mask]).sum(1)<0)
        return {label+'_mae_m':stat(e),label+'_p95_m':stat(e,.95),
                label+'_alarm':int(alarm.sum()),label+'_reverse':int(reverse.sum()),
                label+'_hit':int((alarm&~reverse).sum()) if SHIFTS[shift] else None}
    return dict(**detail,lag_mae_s=stat(np.abs(ticks[usable]-OFFSET)/10.),
                **measures('all',v,usable),**measures('paired',v,common),
                **measures('self',old,common))


def run(a,db,stop,rows):
    db.executescript(DDL)
    with read(a.source) as src,read(a.turns) as turns:
        prior={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
        own=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (prior['study']!='lag_motion_v1' or prior['hashes']['source']!=own['turns']
                or prior['settings']['search']!=TICKS.tolist()
                or any(prior['hashes'][k]!=own[k] for k in
                       ('lag_motion','lag_simulation','lag_study','turn_study','anchor_comparison','frozen_pairs'))):
            raise ValueError('different age grid')
        settings=dict(offset_ticks=OFFSET,fit=FIT,policies=POLICIES,codes=STATUS,minimum=3,
                      contamination='tied_forward',methods=METHODS,training='turn')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(prior)),
                                                       ('settings',json.dumps(settings))])
        groups={}
        aircraft={}
        for i,actor in turns.execute('SELECT id,aircraft FROM turns ORDER BY id'):
            groups.setdefault(actor,[]).append(i)
            aircraft[i]=actor
        for path,condition in CASES:
            clean=choices(src,condition,'control')
            changed=choices(src,condition,'tied_forward')
            held={i:targets(src,turns,path,condition,i) for i in aircraft}
            for m,method in enumerate(METHODS):
                donor,biased=({i:x[:,m] for i,x in data.items()} for data in (clean,changed))
                for policy in POLICIES:
                    stop()
                    results={s:[] for s in SHIFTS}
                    for i,actor in aircraft.items():
                        key=i,condition,method,policy
                        cal=pool(actor,groups,donor,biased,policy)
                        blobs=(json.dumps(cal.donor_ids),pack(cal.group_ticks),pack(cal.ticks,'<f8'),
                               pack(cal.status,'u1'))
                        row=db.execute('''SELECT donors,group_ticks,ticks,status FROM calibration
                                          WHERE id=? AND condition=? AND method=? AND policy=?''',key).fetchone()
                        if row is None:
                            db.execute('INSERT INTO calibration VALUES (?,?,?,?,?,?,?,?)',(*key,*blobs))
                        elif row!=blobs:
                            raise ValueError('target geometry influenced calibration')
                        x,inputs=held[i]
                        for shift,(packet,mask,available,old,actual) in inputs.items():
                            v,status=estimate(x,packet,mask,cal)
                            encoded=pack(v)
                            frozen=unpack(encoded,(SIZE,2)).astype(float)
                            if not np.array_equal(np.isfinite(frozen).all(1),status==0):
                                raise ValueError('invalid transferred estimate')
                            db.execute('INSERT INTO estimates VALUES (?,?,?,?,?,?,?,?)',
                                       (*key,path,shift,encoded,pack(status,'u1')))
                            results[shift].append((cal.ticks,status,frozen,old[:,m+1].astype(float),
                                                   actual.astype(float),available))
                    for shift,records in results.items():
                        rows.append(dict(path=path,condition=condition,method=method,policy=policy,
                                         shift=shift,**score(records,shift)))
                db.commit()
            print('Checked',path,condition,flush=True)
    if (db.execute('SELECT count(*) FROM estimates').fetchone()!=(len(rows)*10,) or
            db.execute('SELECT count(*) FROM calibration').fetchone()!=(20*len(POLICIES)*len(METHODS),)):
        raise ValueError('incomplete transfer')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source','turns','output','csv'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new output paths required')
    files=dict(source=a.source,turns=a.turns)
    for k in ('lag_pool_study','lag_pool','lag_motion','lag_simulation','lag_study','turn_study',
              'frozen_pairs','anchor_comparison'):
        files[k]=Path(__file__).with_name(k+'.py')
    rows=[]
    create(a,'lag_pool_v1',files,lambda db,stop:run(a,db,stop,rows))
    write(a.csv,rows)
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
