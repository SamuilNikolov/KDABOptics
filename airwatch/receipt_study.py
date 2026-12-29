"""Evaluate at radio receipt time with measured optical completions and independent labels."""
import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import numpy as np

from .age_provenance_trials import histories
from .epoch_witness import SEED,optional
from .frozen_pairs import create
from .moving_audit import px,Q
from .persistent_trials import instruments
from .receipt_clock import BUDGETS,CLOCKS,MAX_AGE,PROFILES,asof,bounds

METHODS=('anchor','cap4')
QUEUES=('one','two')
DDL="""
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,source TEXT UNIQUE,first_slot INTEGER);
CREATE TABLE packets(id INTEGER REFERENCES takes,draw INTEGER,j INTEGER,receipt_s REAL,kept INTEGER,
 age_s REAL,primary_s REAL,clock_offset_s REAL,station_m REAL,extra500_m REAL,extra1000_m REAL,
 age_jitter REAL,missing_draw REAL,PRIMARY KEY(id,draw,j)) WITHOUT ROWID;
CREATE TABLE paths(path INTEGER PRIMARY KEY,id INTEGER REFERENCES takes,queue TEXT,budget TEXT,
 UNIQUE(id,queue,budget));
CREATE TABLE joined(path INTEGER REFERENCES paths,draw INTEGER,j INTEGER,tick INTEGER,
 relative_s REAL,completion_s REAL,PRIMARY KEY(path,draw,j)) WITHOUT ROWID;
CREATE TABLE variants(variant INTEGER PRIMARY KEY,path INTEGER REFERENCES paths,method TEXT,
 UNIQUE(path,method));
CREATE TABLE matches(variant INTEGER REFERENCES variants,draw INTEGER,j INTEGER,status TEXT,
 speed_mps REAL,residual_m REAL,PRIMARY KEY(variant,draw,j)) WITHOUT ROWID;
CREATE TABLE histories(variant INTEGER REFERENCES variants,draw INTEGER,early INTEGER,late INTEGER,
 reason TEXT,PRIMARY KEY(variant,draw)) WITHOUT ROWID;
CREATE TABLE arms(arm INTEGER PRIMARY KEY,profile_name TEXT,clock TEXT,UNIQUE(profile_name,clock));
CREATE TABLE calls(variant INTEGER,arm INTEGER REFERENCES arms,draw INTEGER,tagged INTEGER,
 used INTEGER,low_m REAL,high_m REAL,PRIMARY KEY(variant,arm,draw),
 FOREIGN KEY(variant,draw) REFERENCES histories) WITHOUT ROWID;
CREATE VIEW verdicts AS SELECT * FROM calls JOIN histories USING(variant,draw)
 JOIN arms USING(arm) JOIN variants USING(variant) JOIN paths USING(path) JOIN takes USING(id);
CREATE VIEW observations AS SELECT * FROM matches JOIN variants USING(variant)
 JOIN joined USING(path,draw,j) JOIN paths USING(path) JOIN takes USING(id)
 JOIN packets USING(id,draw,j);
"""


def witness(quality,age,extra,z,prob):
    if quality not in CLOCKS:
        raise ValueError('unknown clock')
    if quality in ('primary','reserve'):
        return np.full_like(age,np.nan)
    tag=age+(.0 if quality=='shared' else extra)+z*.05
    if quality in ('partial','prefer'):
        tag=np.where(prob<.4,np.nan,tag)
    return tag


def classify(early,late):
    if early<3 and late<3:
        return 'both_short'
    return 'early_short' if early<3 else 'late_short' if late<3 else 'ready'


def packets(db,take,axis):
    idx,_,_,config,_,_,actor,begin,_,sha,_=take
    _,start,aircraft,point,_=px.reference(config)
    if start!=begin or actor!=aircraft:
        raise ValueError('different simulation')
    t,q,keep,_,noise,_=px.pair.replay.randomize('acquisition_v1_'+actor,'evaluation')
    age=histories(len(t))['jitter'][0]
    frame,primary=instruments(t,q,age)
    offset=(frame-Q[q]+t)[:,:1]
    if (not np.allclose(frame,Q[q]-t+offset,rtol=0.,atol=1e-10)
            or np.max(np.abs(offset))>.0200001 or np.max(np.abs(age-primary))>.0500001):
        raise ValueError('miscalibrated timing inputs')
    rng=np.random.default_rng([SEED,*[int(sha[k:k+8],16) for k in (0,8)]])
    z=rng.uniform(-1.,1.,(len(t),5))
    prob=rng.random((len(t),5))
    station={}
    for ms in (0,500,1000):
        extra=np.zeros_like(age)
        extra[:,5:]=ms*.001
        station[ms]=(point((t-age-extra+start).ravel()).reshape(noise.shape)+noise)@axis
    if t.shape!=(256,10) or np.any(t[:,:5]>=6.7) or np.any(t[:,5:]<9.3):
        raise ValueError('changed radio schedule')
    db.executemany('INSERT INTO packets VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
      ((idx,i,j,float(t[i,j]),int(keep[i,j]),float(age[i,j]),float(primary[i,j]),float(offset[i,0]),
        float(station[0][i,j]),float(station[500][i,j]-station[0][i,j]),
        float(station[1000][i,j]-station[0][i,j]),float(z[i,j-5]) if j>=5 else None,
        float(prob[i,j-5]) if j>=5 else None) for i,j in np.ndindex(t.shape)))
    return t,keep,age,primary,offset,z,prob,station


def simulate(db,variant,states,join,data,axis,arms):
    t,keep,age,primary,offset,z,prob,station=data
    stamp=join.tick
    # Absent joins are never eligible even if the last camera state was valid.
    state=states[stamp].copy()
    state[stamp<0]=np.nan
    speed=state[:,:,1]@axis
    residual=station[0]-state[:,:,0]@axis
    known=np.isfinite(state).all(axis=(2,3))
    active=keep&known&(speed>=8.)
    early=active[:,:5].sum(1)
    late=active[:,5:].sum(1)
    ready=(early>=3)&(late>=3)
    def status(i,j):
        if not keep[i,j]:
            return 'lost'
        if stamp[i,j]<0:
            return 'no_recent_frame'
        if not known[i,j]:
            return 'no_fit'
        return 'slow' if speed[i,j]<8. else 'used'
    db.executemany('INSERT INTO matches VALUES (?,?,?,?,?,?)',
           ((variant,i,j,status(i,j),optional(speed[i,j]),optional(residual[i,j]))
            for i,j in np.ndindex(t.shape)))
    db.executemany('INSERT INTO histories VALUES (?,?,?,?,?)',
           ((variant,i,int(a),int(b),classify(a,b)) for i,(a,b) in enumerate(zip(early,late,strict=True))))
    s=slice(None),slice(5,None)
    for profile,ms in PROFILES.items():
        extra=np.array(ms)*.001
        delta=residual[s]+np.column_stack([station[k][:,j+5]-station[0][:,j+5] for j,k in enumerate(ms)])
        for clock in CLOCKS:
            tag=witness(clock,age[s],extra,z,prob)
            lo,hi,count,used=bounds(speed[s],delta,active[s],join.observed_s[s],primary[s],tag,clock)
            lo[~ready]=np.nan
            hi[~ready]=np.nan
            if (not np.array_equal(np.isfinite(lo)&np.isfinite(hi),ready)
                    or (lo>hi).any() or (used[ready]<3).any()):
                raise ValueError('lost window or inverted bounds')
            arm=arms[profile,clock]
            db.executemany('INSERT INTO calls VALUES (?,?,?,?,?,?,?)',
                       ((variant,arm,j,int(n),int(k),optional(a),optional(b))
                        for j,(n,k,a,b) in enumerate(zip(count,used,lo,hi,strict=True))))


def playback(db,clocks,source,take,arms,stop):
    idx=take[0]
    db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?,?,?)',take)
    axis=px.pair.basis()[0]
    data=packets(db,take,axis)
    estimates={}
    for method in METHODS:
        rows=list(source.execute("""SELECT tick,t_s,e,north,up,ve,vn,vu FROM epochs
                  WHERE id=? AND method=? ORDER BY tick""",(idx,method)))
        if [r[:2] for r in rows]!=list(enumerate(Q)):
            raise ValueError('different optical schedule')
        estimates[method]=np.array([r[2:] for r in rows],float).reshape(len(Q),2,3)
    for queue in QUEUES:
        costs={s:f for s,f in clocks.execute("""SELECT slot,finish_s FROM measured
                     WHERE sha=? AND queue=? ORDER BY slot""",(take[9],queue))}
        ticks=np.rint(Q*30).astype(int)
        done=np.array([costs.get(i,np.nan) for i in ticks])
        if any((np.isfinite(x).all((1,2))&~np.isfinite(done)).any() for x in estimates.values()):
            raise ValueError('unprocessed position')
        for budget in BUDGETS:
            stop()
            path=db.execute('INSERT INTO paths VALUES (NULL,?,?,?)',(idx,queue,budget)).lastrowid
            join=asof(data[0],Q,done,data[4],budget)
            db.executemany('INSERT INTO joined VALUES (?,?,?,?,?,?)',
                 ((path,i,j,int(join.tick[i,j]) if join.tick[i,j]>=0 else None,
                  optional(join.observed_s[i,j]),optional(join.completion_s[i,j]))
                  for i,j in np.ndindex(join.tick.shape)))
            for method in METHODS:
                variant=db.execute('INSERT INTO variants VALUES (NULL,?,?)',(path,method)).lastrowid
                simulate(db,variant,estimates[method],join,data,axis,arms)


def run(a,db,stop):
    db.executescript(DDL)
    def read(path):
        return closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True))
    with read(a.positions) as src,read(a.costs) as times:
        def meta(handle):
            return {k:json.loads(v) for k,v in handle.execute('SELECT * FROM meta')}
        pos=meta(src)
        timing=meta(times)
        hashes=meta(db)['hashes']
        if (pos['study']!='rotating_anchor_v1' or timing['study']!='paced_stereo_audit_v1'
            or timing['hashes']['source']!=pos['hashes']['source']
            or times.execute('SELECT sum(changed_a+changed_b),count(*) FROM measured').fetchone()!=(0,14338)
            or times.execute('SELECT sum(changed) FROM optical').fetchone()!=(0,)
            or any(pos['hashes'][k]!=hashes[k] for k in ('flight','moving_audit','persistent_trials'))):
            raise ValueError('expected identical detections, calibration and optical replay')
        info=dict(methods=METHODS,budgets_s=BUDGETS,queues=QUEUES,profiles_ms=PROFILES,
                  max_age_s=MAX_AGE,clocks=CLOCKS,timestamp_seed=SEED,auxiliary_missing=.4,
                  threshold_m=20,minimum_speed_mps=8,unit='seconds, metres, metres per second')
        db.executemany('INSERT INTO meta VALUES (?,?)',[
           ('optics',json.dumps(pos)),('timing',json.dumps(timing)),('settings',json.dumps(info))])
        arms={(p,c):db.execute('INSERT INTO arms VALUES (NULL,?,?)',(p,c)).lastrowid
              for p in PROFILES for c in CLOCKS}
        for n,take in enumerate(src.execute('SELECT * FROM takes ORDER BY id'),1):
            stop()
            playback(db,times,src,take,arms,stop)
            db.commit()
            print('Joined',n,'of 15',flush=True)
    for table,n in [('packets',38400),('joined',230400),('matches',460800),
                    ('histories',46080),('calls',1382400)]:
        if db.execute('SELECT count(*) FROM '+table).fetchone()[0]!=n:
            raise ValueError('unexpected schedule for '+table)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('positions','costs','output'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    modules=('receipt_study','receipt_clock','rotating_anchor','paced_stereo_audit','moving_audit',
             'epoch_witness','age_provenance_trials','strip_trials','persistent_trials','timing_hints','frozen_pairs')
    files={k:Path(__file__).with_name(k+'.py') for k in modules}
    files.update(positions=a.positions,costs=a.costs,flight=Path(__file__).resolve().parents[1]/'flight.py')
    create(a,'receipt_study_v1',files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
