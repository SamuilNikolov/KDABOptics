"""Challenge calibration transfer under clock changes and yaw misalignment."""
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

import numpy as np

from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .frozen_pairs import create
from .sync_refresh import MODES, STEP, plan
from .sync_study import CASES, FIELDS, N, TEST, TRAIN, T, pack, unpack
from .turn_fit import fit, scores
from .turn_sync import Correction, points

# Source scenarios before and after the midpoint. The previous calibration always uses 'both'.
CONDITIONS={'stable':('both','both'),'clock_reset':('yaw','yaw'),'yaw_reset':('late','late'),
            'yaw_flip':('opposed','opposed'),'both_reset':('clean','clean'),
            'loss':('drop','drop'),'clock_step':('both','yaw')}
START=int(TEST[0])
STOP=int(TEST[-1]+3)
BLOCKS=tuple(range(START,STOP,STEP))
DDL="""
CREATE TABLE takes(id INTEGER,draw INTEGER,aircraft TEXT,leg TEXT,donors TEXT,
 prior_s REAL,prior_deg REAL,PRIMARY KEY(id,draw)) WITHOUT ROWID;
CREATE TABLE plans(id INTEGER,draw INTEGER,scenario TEXT,method TEXT,slot INTEGER,
 n INTEGER,reason TEXT,age_s REAL,heading_deg REAL,proposed_s REAL,proposed_deg REAL,
 age_se_s REAL,heading_se_deg REAL,coupling REAL,
 PRIMARY KEY(id,draw,scenario,method,slot),FOREIGN KEY(id,draw) REFERENCES takes) WITHOUT ROWID;
CREATE TABLE estimates(id INTEGER,draw INTEGER,scenario TEXT,method TEXT,states BLOB,
 flags BLOB,metrics BLOB,PRIMARY KEY(id,draw,scenario,method),
 FOREIGN KEY(id,draw) REFERENCES takes) WITHOUT ROWID;
"""


def replay(eyes,u,v,prior):
    schedule={mode:dict(plan(eyes,u,v,prior,START,STOP,TRAIN,mode)) for mode in MODES}
    # Reconstruct the complete four-second window under each current clock estimate.
    # A changed calibration never revises earlier outputs.
    cache={}
    states=[]
    flags=[]
    for slot in BLOCKS:
        x=[]
        for mode in MODES:
            c=schedule[mode][slot]
            key=c.age_s,c.heading_deg
            if key not in cache:
                cache[key]=points(eyes,u[TRAIN:],v[TRAIN:],c)[0]
            x.append(cache[key][slot-TRAIN-120:slot-TRAIN+STEP])
        y=fit(np.stack(x),np.arange(120,120+STEP,3),'curve4')
        states.append(y.state)
        flags.append(y.status)
    return schedule,np.concatenate(states,axis=1),np.concatenate(flags,axis=1)


def run(a,db,stop):
    db.executescript(DDL)
    with read(a.source) as src:
        src.row_factory=sqlite3.Row
        meta={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
        hashes=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (meta['study']!='sync_study_v1' or any(meta['hashes'][k]!=hashes[k]
                   for k in ('turn_sync','sync_study','turn_fit','turn_study','pair_motion'))):
            raise ValueError('different input study')
        settings=dict(conditions=CONDITIONS,prior='both',modes=MODES,blocks=BLOCKS,step=STEP,
                      test=TEST.tolist(),train=TRAIN,metric_order=FIELDS)
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(meta)),
                                                       ('settings',json.dumps(settings))])
        for r in src.execute("""SELECT * FROM results WHERE scenario='both' AND method='pool_joint'
                                ORDER BY id,draw"""):
            stop()
            key=r['id'],r['draw']
            if r['reason']!='accepted':
                raise ValueError('missing prior calibration')
            prior=Correction(0,'prior',r['age_s'],r['heading_deg'])
            db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?)',
                    (*key,r['aircraft'],r['leg'],r['donors'],prior.age_s,prior.heading_deg))
            eyes=np.asarray(json.loads(r['cameras'])['eyes'])
            truth=unpack(r['truth'],(len(TEST),2,3)).astype(float)
            rate=unpack(r['rate'],(len(TEST),)).astype(float)
            rays={k:unpack(x,(2,len(T),3),'<f8') for k,x in src.execute(
                  'SELECT scenario,rays FROM inputs WHERE id=? AND draw=?',key)}
            for case,(before,after) in CONDITIONS.items():
                u,v=np.concatenate([rays[before][:,:START],rays[after][:,START:]],axis=1)
                plans,states,flags=replay(eyes,u,v,prior)
                errors=scores(states,truth,rate,meta['settings']['heading_deg'])
                if not np.array_equal(np.isfinite(errors[:,:,0]),flags==0):
                    raise ValueError('bad state grid')
                for j,mode in enumerate(MODES):
                    if before==after and (mode=='raw' or before=='both' and mode=='reuse'):
                        base=src.execute("""SELECT states FROM trials WHERE id=? AND draw=?
                                      AND scenario=? AND method=?""",
                                  (*key,before,'raw' if mode=='raw' else 'pool_joint')).fetchone()[0]
                        if not np.allclose(states[j],unpack(base,(len(TEST),2,3)),
                                           atol=.001,rtol=0.,equal_nan=True):
                            raise ValueError('reference mismatch')
                    db.executemany('INSERT INTO plans VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                           ((*key,case,mode,k,*asdict(c).values()) for k,c in plans[mode].items()))
                    db.execute('INSERT INTO estimates VALUES (?,?,?,?,?,?,?)',
                               (*key,case,mode,pack(states[j]),pack(flags[j],'u1'),pack(errors[j])))
            if r['draw']==N-1:
                db.commit()
                print('Verified turn',r['id'],flush=True)
    if (db.execute('SELECT count(*) FROM estimates').fetchone()!=(2520,)
            or db.execute('SELECT count(*) FROM plans').fetchone()!=(40320,)):
        raise ValueError('incomplete schedule')


def summarize(db):
    for case,(_,after) in CONDITIONS.items():
        old=None
        for mode in MODES:
            plan_rows=list(db.execute('''SELECT id,draw,slot,age_s,reason FROM plans
                     WHERE scenario=? AND method=? ORDER BY id,draw,slot''',(case,mode)))
            values=list(db.execute('''SELECT id,draw,metrics FROM estimates WHERE scenario=?
                     AND method=? ORDER BY id,draw''',(case,mode)))
            keys=[(i,j) for i in range(1,11) for j in range(N)]
            if ([(i,j) for i,j,_ in values]!=keys or
                [(i,j,k) for i,j,k,_,_ in plan_rows]!=[(i,j,k) for i,j in keys for k in BLOCKS]):
                raise ValueError('unmatched schedule')
            data=np.stack([unpack(x,(len(TEST),len(FIELDS))) for _,_,x in values]).astype(float)
            if mode=='raw':
                raw=data
            if mode=='reuse':
                old=data
            for ref,baseline in [('raw',raw),('reuse',old)]:
                if baseline is None:
                    continue
                for part,start,end in [('all',0,8),('first',0,2),('middle',2,4),('last',4,8)]:
                    cur=data[:,start*10:end*10]
                    pos=cur[:,:,0]
                    orig=baseline[:,start*10:end*10,0]
                    mask=np.isfinite(orig)&np.isfinite(pos)
                    selected=[(age,r) for _,_,k,age,r in plan_rows if start*30<=k-START<end*30]
                    def mean(v):
                        return round(float(np.nanmean(np.abs(v))),6) if np.isfinite(v).any() else None
                    yield dict(scenario=case,method=mode,reference=ref,period=part,
                          plans=len(selected),updates=sum(r=='accepted' for _,r in selected),
                          reuse=sum(r=='retain' for _,r in selected),
                          failed=sum(r in ('rank','short','limit') for _,r in selected),
                          age_ms=mean(np.array([1000.*(x-CASES[after][0]) for x,_ in selected])),
                          scheduled=pos.size,available=int(np.isfinite(pos).sum()),within5=int((pos<5.).sum()),
                          large=int((pos>=20.).sum()),position_m=mean(pos),speed_mps=mean(cur[:,:,1]),
                          height_m=mean(cur[:,:,2]),course_deg=mean(cur[:,:,4]),paired=int(mask.sum()),
                          paired_m=mean(pos[mask]),prior_m=mean(orig[mask]),
                          lost=int((np.isfinite(orig)&~mask).sum()),gained=int((np.isfinite(pos)&~mask).sum()),
                          harm5=int((pos-orig>=5.).sum()),help5=int((orig-pos>=5.).sum()))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source','output','csv'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if proof.exists() or a.csv.exists():
        p.error('new files required')
    files={k:Path(__file__).with_name(k+'.py') for k in
        ('sync_refresh','refresh_turn_study','turn_sync','sync_study','turn_study','turn_fit',
         'pair_motion','anchor_comparison','frozen_pairs')}
    files['source']=a.source
    create(a,'refresh_turn_study_v1',files,lambda db,stop:run(a,db,stop))
    with read(a.output) as db:
        write(a.csv,list(summarize(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
