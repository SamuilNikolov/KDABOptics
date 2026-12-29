"""Paired 1 Hz experiments with shared and biased auxiliary ages on timed KDAB sightings."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

import numpy as np

from .age_faults import CASES,FAULTS,METHODS,changes,intervals
from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .frozen_pairs import create
from .independent_votes import RULES,apply
from .rolling_evidence import CHANGE,N,PRE
from .rolling_study import DRAWS,SEED,randomize
from .screen_report import counts
from .screen_study import pack,unpack,votes
from .screen_vote import SHIFTS,STATUS

DDL="""
CREATE TABLE ages(profile TEXT,peak_ms INTEGER,fault TEXT,error_s BLOB,observed_s BLOB,
 PRIMARY KEY(profile,peak_ms,fault)) WITHOUT ROWID;
CREATE TABLE decisions(id INTEGER,profile TEXT,peak_ms INTEGER,fault TEXT,method TEXT,votes BLOB,
 PRIMARY KEY(id,profile,peak_ms,fault,method),
 FOREIGN KEY(profile,peak_ms,fault) REFERENCES ages) WITHOUT ROWID;
"""


def metadata(db):
    return {k:json.loads(v) for k,v in db.execute('SELECT * FROM meta')}


def run(a,db,stop):
    db.executescript(DDL)
    with read(a.source) as src,read(a.previous) as ref:
        parent,prior,own=metadata(src),metadata(ref),metadata(db)['hashes']
        if (parent['study']!='freshness_cases_v1' or prior['study']!='independent_study_v1'
                or prior['hashes']['source']!=own['source'] or prior['parent']!=parent
                or parent['settings']['shifts_m']!=list(SHIFTS)
                or parent['hashes']['rolling_study']!=own['rolling_study']
                or any(prior['hashes'][k]!=own[k] for k in ('independent_votes','distinct_reports',
                    'screen_vote','screen_study','screen_report','transition_clock','rolling_evidence'))):
            raise ValueError('incompatible timing studies')
        settings=dict(cases=CASES,faults=FAULTS,rules={k:RULES[k] for k in METHODS},
                      seed=SEED,shifts_m=SHIFTS,opportunities=N,draws=DRAWS,change=CHANGE)
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(prior)),
                                                       ('settings',json.dumps(settings))])
        t,age,_,z,u,kept,_,_=randomize()
        for name,ms in CASES:
            stop()
            x,y=src.execute('SELECT extra_s,epoch_s FROM timelines WHERE profile=? AND peak_ms=?',
                            (name,ms)).fetchone()
            extra=unpack(x,dtype='<f8')
            if not np.array_equal(t-age-extra,unpack(y,dtype='<f8')):
                raise ValueError('different epoch schedule')
            readings={}
            for fault,delta in changes(extra).items():
                tag=np.where(u>=.4,age+z+extra+delta,np.nan)
                readings[fault]=tag
                db.execute('INSERT INTO ages VALUES (?,?,?,?,?)',
                           (name,ms,fault,pack(delta,'<f8'),pack(tag,'<f8')))
            rows=src.execute("""SELECT id,status,reported_m,station_m,speed_mps,relative_s,interval
                FROM packets JOIN optics USING(id) JOIN evidence USING(id,profile,peak_ms)
                WHERE profile=? AND peak_ms=? AND clock='independent_only' ORDER BY id""",(name,ms))
            for i,status,*values,base in rows:
                stop()
                inputs=[unpack(v,dtype='<f8') for v in values]
                present=unpack(status)==STATUS.index('used')
                if not np.array_equal(unpack(status)!=STATUS.index('lost'),kept):
                    raise ValueError('packet omissions differ')
                prior_votes={k:votes(r) for k,r in ref.execute("""SELECT method,votes FROM responses
                            WHERE id=? AND profile=? AND peak_ms=?""",(i,name,ms))}
                for fault,observed in readings.items():
                    b=intervals(*inputs,observed)
                    if fault=='clean' and not np.array_equal(
                            b,unpack(base,(DRAWS,N,2),'<f8'),equal_nan=True):
                        raise ValueError('different projected intervals')
                    for method in METHODS:
                        result=apply(b,present,method)
                        n=None if fault=='clean' else PRE
                        if not np.array_equal(result[...,:n],prior_votes[method][...,:n]):
                            raise ValueError('different control or pre-change votes')
                        db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?)',
                                   (i,name,ms,fault,method,pack(result,'i1')))
            db.commit()
            print('Checked',name,ms,flush=True)
    if db.execute('SELECT count(*) FROM decisions').fetchone()!=(15*len(CASES)*len(FAULTS)*len(METHODS),):
        raise ValueError('incomplete trial')


def arm(db,ids,name,ms,fault,method):
    rows=db.execute("""SELECT id,votes FROM decisions WHERE profile=? AND peak_ms=? AND fault=?
        AND method=? ORDER BY id""",(name,ms,fault,method)).fetchall()
    if [i for i,r in rows]!=ids:
        raise ValueError('unmatched recordings')
    return np.stack([votes(r)[:,1,:,PRE:] for i,r in rows])


def collect(db,src):
    ids=[i for i, in src.execute('SELECT id FROM takes ORDER BY id')]
    if len(ids)!=15:
        raise ValueError('wrong take count')
    for name,ms in CASES:
        for method in METHODS:
            for fault in FAULTS:
                data=arm(db,ids,name,ms,fault,method)
                if fault=='clean':
                    base=data
                for j,m in enumerate(SHIFTS):
                    yield dict(profile=name,peak_ms=ms,method=method,fault=fault,shift_m=m,
                        recordings=len(ids),**counts(data[:,j].reshape(-1,N-CHANGE),
                                                     base[:,j].reshape(-1,N-CHANGE),m))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source','previous','output','csv'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new output paths required')
    files=dict(source=a.source,previous=a.previous)
    for k in ('age_fault_study','age_faults','independent_votes','screen_vote','screen_study',
              'screen_report','distinct_reports','rolling_evidence','rolling_study',
              'transition_clock','anchor_comparison','frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    create(a,'age_faults_v1',files,lambda db,stop:run(a,db,stop))
    with read(a.output) as db,read(a.source) as src:
        write(a.csv,list(collect(db,src)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
