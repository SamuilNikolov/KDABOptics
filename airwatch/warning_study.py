"""Test timing warnings before, during and after a change in calibrated stereo geometry."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np

from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .frozen_pairs import create
from .refresh_turn_study import MODES, START, TEST, T, replay
from .sync_study import SIGMA, VIEWS, VIEW, pack, unpack
from .sync_warning import RULES, evidence, hold, residual
from .turn_fit import REASONS, scores
from .turn_sync import Correction

# Shift onset in 10 Hz ticks after the first score, or no change. A yaw-only
# change is a competing explanation for an apparent relative timing fault.
CASES={'steady':('both',None,False),'missing':('both',None,True),
       'step0':('yaw',0,False),'step2':('yaw',20,False),'step4':('yaw',40,False),
       'lost0':('yaw',0,True),'lost2':('yaw',20,True),'lost4':('yaw',40,True),
       'pointing':('late',20,False)}
F=VIEWS[VIEW][0]/2/np.tan(np.radians(VIEWS[VIEW][2]/2))
NOMINAL=float(np.sqrt(2.)*SIGMA/F)
DDL="""
CREATE TABLE runs(id INTEGER,draw INTEGER,aircraft TEXT,leg TEXT,prior_s REAL,
 prior_deg REAL,donors TEXT,PRIMARY KEY(id,draw)) WITHOUT ROWID;
CREATE TABLE signals(id INTEGER,draw INTEGER,scenario TEXT,angles BLOB,
 old_state BLOB,fresh_state BLOB,old_status BLOB,fresh_status BLOB,old_metrics BLOB,fresh_metrics BLOB,
 PRIMARY KEY(id,draw,scenario),FOREIGN KEY(id,draw) REFERENCES runs) WITHOUT ROWID;
CREATE TABLE diagnostics(id INTEGER,draw INTEGER,scenario TEXT,method TEXT,
 samples BLOB,score BLOB,alarm BLOB,PRIMARY KEY(id,draw,scenario,method),
 FOREIGN KEY(id,draw,scenario) REFERENCES signals) WITHOUT ROWID;
"""


def switch(alarm,pause):
    """Latch the first warning. Suppress output during reacquisition, then use rolling fits."""
    if alarm.ndim!=1 or alarm.dtype.kind!='b' or pause not in (0,10,20):
        raise ValueError('invalid alarm sequence')
    first=alarm&(np.cumsum(alarm)==1)
    rolling=np.logical_or.accumulate(alarm)
    withheld=hold(first,pause) if pause else np.zeros_like(rolling)
    return np.where(withheld,2,rolling.astype(int))


def splice(rays,loss,case):
    after,at,missing=CASES[case]
    split=len(T) if at is None else START+3*at
    joined=np.concatenate((rays['both'][:,:split],rays[after][:,split:]),axis=1)
    if missing:
        joined[:,loss]=np.nan
    return joined


def run(a,db,stop):
    db.executescript(DDL)
    with read(a.source) as src,read(a.repeat) as earlier:
        def meta(d):
            return {k:json.loads(v) for k,v in d.execute('SELECT * FROM meta')}
        parent,prior,own=meta(src),meta(earlier),meta(db)['hashes']
        if (parent['study']!='sync_study_v1' or prior['study']!='refresh_turn_study_v1'
                or prior['hashes']['source']!=own['source']
                or any(prior['hashes'][k]!=own[k] for k in
                       ('sync_study','turn_fit','turn_sync','sync_refresh','refresh_turn_study','pair_motion'))):
            raise ValueError('incompatible sources')
        settings=dict(cases=CASES,rules=RULES,sigma_rad=NOMINAL,slots=TEST.tolist(),fit_status=REASONS,
                      metric_order=parent['settings']['metrics'],methods=['reuse','roll2'],pauses=[0,10,20])
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(parent)),
                                                       ('settings',json.dumps(settings))])
        import sqlite3
        src.row_factory=sqlite3.Row
        for r in src.execute("""SELECT * FROM results WHERE scenario='both' AND method='pool_joint'
                                ORDER BY id,draw"""):
            stop()
            key=r['id'],r['draw']
            if r['reason']!='accepted':
                raise ValueError('missing prior')
            cal=Correction(0,'prior',r['age_s'],r['heading_deg'])
            db.execute('INSERT INTO runs VALUES (?,?,?,?,?,?,?)',
                     (*key,r['aircraft'],r['leg'],cal.age_s,cal.heading_deg,r['donors']))
            eyes=np.asarray(json.loads(r['cameras'])['eyes'])
            rays={k:unpack(x,(2,len(T),3),'<f8') for k,x in src.execute(
                  'SELECT scenario,rays FROM inputs WHERE id=? AND draw=?',key)}
            rng=np.random.default_rng(r['seed'])
            rng.normal(size=(2,6,len(T),2))
            loss=rng.random((6,len(T)))[r['draw']]<.1
            for name in CASES:
                u,v=splice(rays,loss,name)
                if name=='missing' and not np.array_equal(np.stack([u,v]),rays['drop'],equal_nan=True):
                    raise ValueError('different loss pattern')
                angle=residual(eyes,u,v,cal)
                diagnostic={m:evidence(angle,TEST,NOMINAL,m) for m in RULES}
                _,x,y=replay(eyes,u,v,cal)
                active=[list(MODES).index(m) for m in ('reuse','roll2')]
                states,flags=x[active],y[active]
                truth=unpack(r['truth'],(len(TEST),2,3)).astype(float)
                rate=unpack(r['rate'],(len(TEST),)).astype(float)
                metrics=scores(states,truth,rate,parent['settings']['heading_deg'])
                check={'steady':'stable','missing':'loss','step0':'clock_step'}.get(name)
                if check:
                    for j,method in enumerate(('reuse','roll2')):
                        old=earlier.execute('''SELECT states FROM estimates WHERE id=? AND draw=?
                                    AND scenario=? AND method=?''',(*key,check,method)).fetchone()[0]
                        if not np.allclose(states[j],unpack(old,(len(TEST),2,3)),
                                           rtol=0,atol=.001,equal_nan=True):
                            raise ValueError('reference mismatch')
                db.execute('INSERT INTO signals VALUES (?,?,?,?,?,?,?,?,?,?)',
                     (*key,name,pack(angle,'<f8'),*map(pack,states),*(pack(f,'u1') for f in flags),
                      *map(pack,metrics)))
                for m,d in diagnostic.items():
                    db.execute('INSERT INTO diagnostics VALUES (?,?,?,?,?,?,?)',
                        (*key,name,m,pack(d.n,'u1'),pack(d.score,'<f8'),pack(d.warning,'u1')))
            if r['draw']==5:
                db.commit()
                print('Verified turn',r['id'],flush=True)
    if db.execute('SELECT count(*) FROM diagnostics').fetchone()!=(2160,):
        raise ValueError('incomplete archive')


def summary(db):
    def first(x):
        return np.where(x.any(1),x.argmax(1),-1)
    def n(x):
        return int(x.sum())
    def median(t):
        return round(float(np.median(t)/10.),4) if len(t) else None
    for name,(_,step,_) in CASES.items():
        start=step or 0
        records=list(db.execute('''SELECT id,draw,old_metrics,fresh_metrics FROM signals
                                    WHERE scenario=? ORDER BY id,draw''',(name,)))
        keys=[(i,j) for i in range(1,11) for j in range(6)]
        if [(r[0],r[1]) for r in records]!=keys:
            raise ValueError('missing evaluations')
        old,fresh=[np.stack([unpack(r[j],(len(TEST),7)) for r in records]).astype(float) for j in (2,3)]
        for method in ('reuse','roll2',*RULES):
            control=method in ('reuse','roll2')
            if control:
                alarm=np.zeros(old.shape[:2],bool)
                available=None
            else:
                rows=list(db.execute('''SELECT id,draw,score,alarm FROM diagnostics
                               WHERE scenario=? AND method=? ORDER BY id,draw''',(name,method)))
                if [(r[0],r[1]) for r in rows]!=keys:
                    raise ValueError('missing warning inputs')
                alarm=np.stack([unpack(r[3],(len(TEST),),'u1') for r in rows]).astype(bool)
                available=n(np.isfinite(np.stack([unpack(r[2],(len(TEST),),'<f8') for r in rows])))
            at=first(alarm)
            early=(at>=0)&(at<start)
            hit=(at>=start)
            aim=at-start
            for pause in ((0,) if control else (0,10,20)):
                mode=(np.full_like(alarm,int(method=='roll2'),dtype=int) if control
                      else np.stack([switch(a,pause) for a in alarm]))
                state=np.where((mode==0)[...,None],old,np.where((mode==1)[...,None],fresh,np.nan))
                post=state[:,start:]
                dist=post[:,:,0]
                baseline=old[:,start:,0]
                ok=np.isfinite(dist)
                accurate=dist<5.
                regained=first(accurate&np.column_stack([np.zeros(len(dist),bool),accurate[:,:-1]]))
                before=(np.arange(len(TEST)-start)[None,:]<aim[:,None])|(at[:,None]<0)
                def mae(v):
                    return round(float(np.nanmean(np.abs(v))),5) if np.isfinite(v).any() else None
                yield dict(scenario=name,method=method,pause_s=pause/10.,sequences=len(records),
                      warning_checks=available,alerts=None if control else n(at>=0),
                      pre_alerts=None if control else n(early),post_alerts=None if control else n(hit),
                      missed=None if control else n(at<0),delay_s=None if control else median(aim[hit]),
                      by1s=None if control else n(hit&(aim<=10)),scheduled=dist.size,
                      available=n(ok),within5=n(accurate),large=n(dist>=20.),
                      large_before_warning=None if control else n((baseline>=20.)&before),
                      lost_accurate=n((baseline<5.)&~ok),harm5=n(dist-baseline>=5.),
                      recovered=n(regained>=0),second_accurate_s=median(regained[regained>=0]),
                      position_m=mae(dist),speed_mps=mae(post[:,:,1]),
                      withheld=n(mode[:,start:]==2),long_errors=n((dist>=20.).any(1)))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source','repeat','output','csv'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if proof.exists() or a.csv.exists():
        p.error('new files required')
    files={k:Path(__file__).with_name(k+'.py') for k in ('sync_refresh','sync_warning','warning_study',
         'refresh_turn_study','turn_sync','sync_study','turn_study','turn_fit',
         'pair_motion','anchor_comparison','frozen_pairs')}
    files.update(source=a.source,repeat=a.repeat)
    create(a,'warning_study_v1',files,lambda db,stop:run(a,db,stop))
    with read(a.output) as db:
        write(a.csv,list(summary(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
