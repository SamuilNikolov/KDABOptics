"""Test independent position-epoch readings on the KDAB matched stereo archive."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import numpy as np

from . import freshness_anchor as replay
from .frozen_pairs import create
from .source_window import infer,RULES,STATUS

SEED=293771
# Added position age in ms, chronologically for the five late packets.
PROFILES={'nominal':(0,)*5,'step250':(250,)*5,'step500':(500,)*5,'step1000':(1000,)*5,
          'change500':(0,0,500,500,500),'change1000':(0,0,1000,1000,1000)}
TAGS={'fine':.05,'coarse':.15,'sparse':.05,'cut':.05,'absent':.05,'shared':.05,'biased':.05}
DDL="""
CREATE TABLE takes(id INTEGER PRIMARY KEY,profile TEXT,config TEXT,sky TEXT,seed TEXT,start_s REAL,
 source TEXT,UNIQUE(profile,source));
CREATE TABLE histories(id INTEGER REFERENCES takes,draw INTEGER,shared INTEGER,both INTEGER,
 early INTEGER,late INTEGER,parent_status TEXT,PRIMARY KEY(id,draw)) WITHOUT ROWID;
CREATE TABLE samples(id INTEGER,draw INTEGER,j INTEGER,snapshot_s REAL,tick INTEGER,kept INTEGER,
 used INTEGER,speed_mps REAL,residual_m REAL,exposure_s REAL,age_s REAL,tag_s REAL,jitter REAL,prob REAL,
 age250_m REAL,age500_m REAL,age1000_m REAL,
 PRIMARY KEY(id,draw,j),FOREIGN KEY(id,draw) REFERENCES histories) WITHOUT ROWID;
CREATE TABLE runs(run INTEGER PRIMARY KEY,pattern TEXT,quality TEXT,rule TEXT,UNIQUE(pattern,quality,rule));
CREATE TABLE results(run INTEGER REFERENCES runs,id INTEGER,draw INTEGER,count_tags INTEGER,
 status INTEGER,offset_min_s REAL,offset_max_s REAL,low_m REAL,high_m REAL,
 PRIMARY KEY(run,id,draw),FOREIGN KEY(id,draw) REFERENCES histories) WITHOUT ROWID;
CREATE VIEW comparison AS SELECT * FROM results JOIN runs USING(run)
 JOIN histories USING(id,draw) JOIN takes USING(id);
"""


def secondary(age,delay,jitter,prob,kind):
    # Only the simulator knows state epoch. A shared failure has independent
    # measurement noise but repeats the same wrong source epoch.
    observed=age+(0. if kind=='shared' else delay)+jitter*TAGS[kind]
    if kind=='biased':
        observed+=.20
    elif kind=='sparse':
        observed=np.where(prob<.4,np.nan,observed)
    elif kind=='cut':
        observed[:,2:]=np.nan
    elif kind=='absent':
        observed[:]=np.nan
    return observed


def window(result,prefix,take):
    return np.asarray(result.execute("""SELECT low_m,high_m FROM windows WHERE id=? AND
        method='cap4' AND extra_ms=? AND clock=? ORDER BY draw""",(take,prefix[0],prefix[1])).fetchall(),float)


def optional(x):
    return float(x) if np.isfinite(x) else None


def process(db,src,ref,take,runs):
    idx,profile,config,sky,seed,start_s,source=take
    db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?)',take)
    info=list(ref.execute('SELECT draw,shared,both FROM support WHERE id=? ORDER BY draw',(idx,)))
    parent=list(src.execute("""SELECT draw,early,late,control FROM draws
                 WHERE id=? AND method='cap4' ORDER BY draw""",(idx,)))
    if [x[0] for x in info]!=list(range(256)) or [x[0] for x in parent]!=list(range(256)):
        raise ValueError('incomplete support')
    db.executemany('INSERT INTO histories VALUES (?,?,?,?,?,?,?)',
                   ((idx,*r,*v[1:]) for r,v in zip(info,parent,strict=True)))
    selected=np.flatnonzero([r[1] for r in info])
    _,start,actor,point,_=replay.px.reference(config)
    axis=replay.px.pair.basis()[0]
    def pos(t):
        return point(t+start)
    t,q,keep,*_=replay.px.pair.replay.randomize('acquisition_v1_'+actor,'evaluation')
    age=replay.histories(len(t))['jitter'][0]
    frame,primary=replay.instruments(t,q,age)
    rows=src.execute("""SELECT e,north,up,ve,vn,vu FROM epochs WHERE id=? AND method='cap4'
                        ORDER BY tick""",(idx,)).fetchall()
    x=np.asarray(rows,float).reshape(len(replay.Q),2,3)
    times,active,speed,residual,*_=replay.observations((x,np.zeros(len(x),bool),None),actor,pos,axis)
    np.testing.assert_array_equal(t,times)
    ok=active&(t>=9.3)&(t<14.7)
    if ok[:,:5].any() or not np.array_equal(ok.sum(-1),[r[2] for r in parent]):
        raise ValueError('time schedule mismatch')
    nominal=window(ref,(0,'paired'),idx)
    if not np.array_equal(np.isfinite(nominal[:,0]),np.asarray([r[1] for r in info],bool)):
        raise ValueError('cap4 eligibility changed')
    rng=np.random.default_rng([SEED,*[int(source[k:k+8],16) for k in (0,8)]])
    z=rng.uniform(-1.,1.,(256,5))
    prob=rng.random((256,5))
    shifts={ms:replay.hidden(pos,t-age,axis,ms)[:,5:] for ms in replay.DELAYS}
    def samples():
        for draw in range(256):
            for j in range(5):
                s=draw,j+5
                yield (idx,draw,j,float(t[s]),int(q[s]),int(keep[s]),int(ok[s]),
                       optional(speed[s]),optional(residual[s]),float(frame[s]),float(age[s]),
                       float(primary[s]),float(z[draw,j]),float(prob[draw,j]),
                       *(float(shifts[ms][draw,j]) for ms in (250,500,1000)))
    db.executemany('INSERT INTO samples VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',samples())
    if not len(selected):
        return
    s=selected,slice(5,None)
    for pattern,ages in PROFILES.items():
        delay=np.array(ages,dtype=float)*.001
        delta=residual[s]+np.column_stack([shifts[ms][selected,j] for j,ms in enumerate(ages)])
        if len(set(ages))==1:
            # Replay both published controls on exactly the same histories.
            for name,extra in (('paired',0.),('reserve',1.)):
                actual=replay.estimate(residual+replay.hidden(pos,t-age,axis,ages[0]),speed,t,
                            active,frame+primary-.07,frame+primary+.07+extra).late
                expected=window(ref,(ages[0],name),idx)
                np.testing.assert_allclose(np.column_stack([actual.lower,actual.upper]),expected,
                                             atol=1e-6,rtol=0,equal_nan=True)
        for quality,radius in TAGS.items():
            sensor=secondary(age[s],delay,z[selected],prob[selected],quality)
            for rule in RULES:
                result=infer(delta,speed[s],ok[s],frame[s],primary[s],sensor,radius,rule)
                if quality=='absent' and rule=='reserve' and len(set(ages))==1:
                    np.testing.assert_allclose(np.column_stack([result.lower_m,result.upper_m]),
                                      expected[selected],atol=1e-6,rtol=0)
                key=runs[pattern,quality,rule]
                db.executemany('INSERT INTO results VALUES (?,?,?,?,?,?,?,?,?)',
                    ((key,idx,int(draw),int(result.tagged[j]),int(result.status[j]),
                      float(result.correction_min_s[j]),float(result.correction_max_s[j]),
                      optional(result.lower_m[j]),optional(result.upper_m[j]))
                     for j,draw in enumerate(selected)))


def run(a,db,stop):
    db.executescript(DDL)
    src=sqlite3.connect(a.positions.resolve().as_uri()+'?mode=ro',uri=True)
    ref=sqlite3.connect(a.controls.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        parent={k:json.loads(v) for k,v in ref.execute('SELECT * FROM meta')}
        hashes=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (parent['study']!='freshness_anchor_v1' or parent['hashes']['code']!=hashes['freshness_anchor']
                or any(parent['hashes'][k]!=hashes[k] for k in
                  ('positions','moving_audit','persistent_trials','age_provenance_trials','timing_hints',
                   'flight','optics','pixel_audit','absolute_gap'))):
            raise ValueError('inputs changed')
        db.execute("INSERT INTO meta VALUES ('lineage',?)",(json.dumps(parent),))
        db.execute("INSERT INTO meta VALUES ('design',?)",(json.dumps(dict(ages_ms=PROFILES,
            radius_s=TAGS,seed=SEED,status=STATUS,correction='cap4',rules=RULES)),))
        runs={(p,k,r):i for i,(p,k,r) in enumerate(
              (p,k,r) for p in PROFILES for k in TAGS for r in RULES)}
        db.executemany('INSERT INTO runs VALUES (?,?,?,?)',((i,*key) for key,i in runs.items()))
        takes=list(ref.execute('SELECT * FROM takes ORDER BY id'))
        if len(takes)!=110:
            raise ValueError('missing recordings')
        for n,take in enumerate(takes,1):
            stop()
            process(db,src,ref,take,runs)
            if n%10==0:
                db.commit()
                print('Validated',n,'of 110',flush=True)
        total=db.execute('SELECT sum(shared) FROM histories').fetchone()[0]
        if db.execute('SELECT count(*) FROM results').fetchone()[0]!=total*len(runs):
            raise ValueError('incomplete comparison')
    finally:
        ref.close()
        src.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('positions','controls','output'):
        p.add_argument(key,type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    files=dict(positions=a.positions,controls=a.controls,code=Path(__file__))
    for key in ('source_window','freshness_anchor','moving_audit','persistent_trials','absolute_gap',
                'pixel_audit','age_provenance_trials','frozen_pairs','timing_hints'):
        files[key]=Path(__file__).with_name(key+'.py')
    for key in ('flight','optics'):
        files[key]=Path(__file__).resolve().parents[1]/(key+'.py')
    create(a,'epoch_witness_v1',files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
