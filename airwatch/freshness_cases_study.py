"""Measure omitted-latency profiles against the same timed KDAB moving observations."""
import argparse
from datetime import datetime
import json
from pathlib import Path

import numpy as np

from .distinct_study import read
from .freshness_cases import CLOCKS, SEED, compare, plans, schedules
from .frozen_pairs import create
from .moving_audit import px
from .rolling_evidence import CHANGE, N
from .rolling_study import DRAWS, randomize
from .screen_study import pack, unpack, votes
from .screen_vote import SHIFTS, STATUS, actions

DDL="""
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,source TEXT,first_slot INTEGER,
 rig TEXT,original_id INTEGER,overlap INTEGER,UNIQUE(rig,source,profile));
CREATE TABLE timelines(profile TEXT,peak_ms INTEGER,extra_s BLOB,epoch_s BLOB,PRIMARY KEY(profile,peak_ms))
 WITHOUT ROWID;
CREATE TABLE optics(id INTEGER PRIMARY KEY REFERENCES takes,indices BLOB,relative_s BLOB,
 status BLOB,station_m BLOB,speed_mps BLOB);
CREATE TABLE packets(id INTEGER REFERENCES takes,profile TEXT,peak_ms INTEGER,reported_m BLOB,
 PRIMARY KEY(id,profile,peak_ms),FOREIGN KEY(profile,peak_ms) REFERENCES timelines) WITHOUT ROWID;
CREATE TABLE evidence(id INTEGER,profile TEXT,peak_ms INTEGER,clock TEXT,interval BLOB,votes BLOB,
 PRIMARY KEY(id,profile,peak_ms,clock),FOREIGN KEY(id,profile,peak_ms) REFERENCES packets) WITHOUT ROWID;
"""


def run(a,db,stop):
    db.executescript(DDL)
    with read(a.screen) as src,read(a.grid) as grid:
        def meta(d):
            return {k:json.loads(v) for k,v in d.execute('SELECT * FROM meta')}
        parent,own=meta(src),meta(db)['hashes']
        if (parent['study']!='screen_study_v1' or parent['hashes']['grid']!=own['grid']
                or parent['settings']['shifts_m']!=list(SHIFTS) or
                any(parent['hashes'][k]!=own[k] for k in ('moving_audit','rolling_study',
                    'flight','screen_vote','screen_study','path_fallback','distinct_reports'))):
            raise ValueError('different parent study')
        settings=dict(clocks=CLOCKS,cases=list(plans()),seed=SEED,transitions=[.30,.75],change=CHANGE,
                      shifts_m=SHIFTS,opportunities=N,draws=DRAWS)
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(parent)),
                                                       ('settings',json.dumps(settings))])
        axis=np.array(parent['settings']['axis'])
        t,age,primary,z,u,kept,offset,noise=randomize()
        cases=schedules(DRAWS)
        for key,extra in cases.items():
            db.execute('INSERT INTO timelines VALUES (?,?,?,?)',
                 (*key,pack(extra,'<f8'),pack(t-age-extra,'<f8')))
        for num,take in enumerate(src.execute("SELECT * FROM takes WHERE rig='moving' ORDER BY id"),1):
            stop()
            db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',take)
            i=take[0]
            _,start,actor,point,_=px.reference(take[3])
            if (start,actor)!=(take[7],take[6]):
                raise ValueError('different simulated path')
            row=src.execute("""SELECT ticks,relative_s,report_m,status FROM schedules JOIN signals
                         USING(id,delivery) WHERE id=? AND delivery='timed' AND arm='original'""",(i,)).fetchone()
            indices=unpack(row[0],dtype='<i2')
            frame=unpack(row[1],dtype='<f8')
            status=unpack(row[3])
            active=status==STATUS.index('used')
            states=np.asarray(grid.execute("""SELECT e,north,up,ve,vn,vu FROM fits WHERE id=?
                                    ORDER BY tick""",(i,)).fetchall(),float).reshape(131,2,3)
            pos,v=(states@axis).T
            station=np.where(active,pos[indices],np.nan)
            speed=np.where(active,v[indices],np.nan)
            if not np.array_equal(kept,status!=STATUS.index('lost')) or np.any(active&(indices<0)):
                raise ValueError('different omissions')
            db.execute('INSERT INTO optics VALUES (?,?,?,?,?,?)',
                      (i,row[0],row[1],row[3],pack(station,'<f8'),pack(speed,'<f8')))
            for case,extra in cases.items():
                reported=(point(start+(t-age-extra).ravel())@axis).reshape(t.shape)+noise
                db.execute('INSERT INTO packets VALUES (?,?,?,?)',(i,*case,pack(reported,'<f8')))
                if case==('sustained',500):
                    np.testing.assert_allclose(reported,unpack(row[2],dtype='<f8'),rtol=0.,atol=1.e-8)
                for clock in CLOCKS:
                    interval=compare(reported,station,speed,frame,primary,age+z+extra,age+z,u>=.4,clock)
                    result=actions(interval)
                    if case==('sustained',500) and clock in parent['settings']['clocks']:
                        saved=src.execute("""SELECT values_blob FROM votes WHERE id=? AND clock=?
                                   AND arm='original' AND delivery='timed'""",(i,clock)).fetchone()[0]
                        if not np.array_equal(votes(saved),result):
                            raise ValueError('parent votes disagree')
                    db.execute('INSERT INTO evidence VALUES (?,?,?,?,?,?)',
                               (i,*case,clock,pack(interval,'<f8'),pack(result,'i1')))
            db.commit()
            print('Verified',num,'of 15 moving recordings',flush=True)
    if db.execute('SELECT count(*) FROM evidence').fetchone()!=(15*len(cases)*len(CLOCKS),):
        raise ValueError('incomplete study')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('screen','grid','output'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    files=dict(screen=a.screen,grid=a.grid,flight=Path(__file__).resolve().parents[1]/'flight.py')
    for k in ('freshness_cases_study','freshness_cases','screen_study','screen_vote','rolling_study',
              'rolling_evidence','transition_clock','distinct_reports','path_fallback',
              'moving_audit','pixel_audit','frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    create(a,'freshness_cases_v1',files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
