"""Test externally specified shared-delay ranges and abrupt changes on timed optical tracks."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

import numpy as np

from .age_envelope import CAMERA,CAP,NOISE,project
from .age_fault_study import metadata
from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .frozen_pairs import create
from .independent_votes import apply
from .rolling_evidence import CHANGE,N,PRE
from .rolling_study import randomize
from .screen_report import counts
from .screen_study import pack,unpack,votes
from .screen_vote import SHIFTS,STATUS
from .share_range import CASES,RANGES,fractions,limits

DDL="""
CREATE TABLE timings(profile TEXT,peak_ms INTEGER,fault TEXT,tag_s BLOB,
 PRIMARY KEY(profile,peak_ms,fault)) WITHOUT ROWID;
CREATE TABLE windows(profile TEXT,peak_ms INTEGER,fault TEXT,rule TEXT,
 low_s BLOB,high_s BLOB,conflict BLOB,PRIMARY KEY(profile,peak_ms,fault,rule),
 FOREIGN KEY(profile,peak_ms,fault) REFERENCES timings) WITHOUT ROWID;
CREATE TABLE actions(id INTEGER,profile TEXT,peak_ms INTEGER,fault TEXT,rule TEXT,votes BLOB,
 PRIMARY KEY(id,profile,peak_ms,fault,rule),
 FOREIGN KEY(profile,peak_ms,fault,rule) REFERENCES windows) WITHOUT ROWID;
"""


def replay(db,control,samples,key,rule,primary,tag):
    window=limits(primary,tag,rule)
    lo,hi,bad=window
    db.execute('INSERT INTO windows VALUES (?,?,?,?,?,?,?)',
               (*key,rule,pack(lo,'<f8'),pack(hi,'<f8'),pack(bad,'u1')))
    rows=[]
    for i,(present,inputs) in samples.items():
        result=apply(project(inputs,window),present,'pair3')
        if control and not np.array_equal(result,control[i]):
            raise ValueError('different parent decisions')
        db.execute('INSERT INTO actions VALUES (?,?,?,?,?,?)',(i,*key,rule,pack(result,'i1')))
        rows.append(result[:,1,:,PRE:])
    return window,np.concatenate(rows,axis=1)


def run(a,db,stop,rows):
    db.executescript(DDL)
    with read(a.source) as src,read(a.previous) as previous:
        prior=metadata(previous)
        own=metadata(db)['hashes']
        if (prior['study']!='envelope_v1' or prior['hashes']['source']!=own['source']
                or any(prior['hashes'][k]!=own[k] for k in
                       ('age_envelope','screen_study','screen_vote','independent_votes','rolling_study',
                        'rolling_evidence','screen_report','transition_clock','distinct_reports'))):
            raise ValueError('incompatible replay')
        schedule=fractions()
        settings=dict(cases=CASES,shares={k:v.tolist() for k,v in schedule.items()},
                      limits=RANGES,cap_s=CAP,noise_s=NOISE,margin_s=CAMERA,
                      method='pair3',shifts_m=SHIFTS)
        db.executemany('INSERT INTO meta VALUES (?,?)',[('settings',json.dumps(settings)),
                                                       ('parent',json.dumps(prior))])
        t,age,primary,z,u,kept,_,_=randomize()
        controls=0
        for name,ms in CASES:
            raw=src.execute("""SELECT id,status,reported_m,station_m,speed_mps,relative_s
                 FROM packets JOIN optics USING(id) WHERE profile=? AND peak_ms=? ORDER BY id""",(name,ms))
            samples={i:(unpack(status)==STATUS.index('used'),[unpack(x,dtype='<f8') for x in values])
                     for i,status,*values in raw}
            if len(samples)!=15:
                raise ValueError('missing takes')
            x,y=src.execute('SELECT extra_s,epoch_s FROM timelines WHERE profile=? AND peak_ms=?',
                            (name,ms)).fetchone()
            extra=unpack(x,dtype='<f8')
            if not np.array_equal(t-age-extra,unpack(y,dtype='<f8')):
                raise ValueError('different schedule')
            for fault,ratio in schedule.items():
                key=name,ms,fault
                tag=np.where(u>=.4,age+z+extra-ratio*extra,np.nan)
                db.execute('INSERT INTO timings VALUES (?,?,?,?)',(*key,pack(tag,'<f8')))
                eligible=kept&np.isfinite(tag)&(np.arange(N)>=CHANGE)
                for rule in RANGES:
                    stop()
                    control=None
                    if (rule in ('unknown','max50') and name!='ramp'
                            and fault in ('clean','share10','share50','shared')):
                        label='share50' if rule=='max50' else 'share100'
                        control={i:votes(v) for i,v in previous.execute("""SELECT id,votes FROM actions
                            WHERE profile=? AND peak_ms=? AND fault=? AND rule=?""",(*key,label))}
                        if set(control)!=set(samples):
                            raise ValueError('missing parent decisions')
                        controls+=len(control)
                    (lo,hi,bad),output=replay(db,control,samples,key,rule,primary,tag)
                    if rule=='unknown':
                        base=output
                    valid=eligible&~bad
                    missed=valid&((lo>age+extra-CAMERA+1.e-10)|(hi<age+extra+CAMERA-1.e-10))
                    info=dict(profile=name,peak_ms=ms,fault=fault,rule=rule,recordings=len(samples),
                        tags=int(eligible.sum()),conflicts=int((eligible&bad).sum()),
                        missed_age=int(missed.sum()),width_ms=round(1000.*float((hi-lo)[valid].mean()),5)
                        if valid.any() else None)
                    for j,m in enumerate(SHIFTS):
                        rows.append(dict(**info,shift_m=m,**counts(output[j],base[j],m)))
            db.commit()
            print('Verified',name,ms,flush=True)
    expected=15*len(CASES)*len(fractions())*len(RANGES)
    if controls!=360 or db.execute('SELECT count(*) FROM actions').fetchone()!=(expected,):
        raise ValueError('incomplete experiment')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source','previous','output','csv'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new outputs required')
    files=dict(source=a.source,previous=a.previous)
    for k in ('share_range','share_study','age_envelope','screen_study','screen_vote',
              'independent_votes','rolling_study','rolling_evidence','screen_report',
              'transition_clock','distinct_reports','age_fault_study','anchor_comparison','frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    rows=[]
    create(a,'share_range_v1',files,lambda db,stop:run(a,db,stop,rows))
    write(a.csv,rows)
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
