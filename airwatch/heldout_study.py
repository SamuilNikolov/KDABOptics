"""Apply held-out synchronized thresholds to matched image-level clock-delay controls."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

import numpy as np

from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .frozen_pairs import create
from .heldout_alarm import FEATURES,QUANTILES,calibrate,crossing,features
from .pixel_warning import DELAYS,ONSET,TICKS
from .turn_study import pack,unpack

LANDMARKS=('anchor','center')
SPLIT=int(np.searchsorted(TICKS,ONSET))
DDL="""
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,source TEXT,first_slot INTEGER,
 rig TEXT,original_id INTEGER,overlap INTEGER,UNIQUE(rig,source,profile));
CREATE TABLE traces(id INTEGER REFERENCES takes,landmark TEXT,delay INTEGER,values_blob BLOB,
 PRIMARY KEY(id,landmark,delay)) WITHOUT ROWID;
CREATE TABLE cutoffs(id INTEGER REFERENCES takes,landmark TEXT,feature TEXT,q REAL,
 threshold REAL,donors TEXT,PRIMARY KEY(id,landmark,feature,q)) WITHOUT ROWID;
CREATE TABLE decisions(id INTEGER,landmark TEXT,delay INTEGER,feature TEXT,q REAL,
 first_tick INTEGER,post_checks INTEGER,
 PRIMARY KEY(id,landmark,delay,feature,q),FOREIGN KEY(id,landmark,feature,q) REFERENCES cutoffs,
 FOREIGN KEY(id,landmark,delay) REFERENCES traces) WITHOUT ROWID;
"""


def run(a,db,stop):
    db.executescript(DDL)
    with read(a.source) as src:
        parent={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
        own=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (parent['study']!='pixel_warning_study_v1' or parent['hashes']['pixel_warning']!=own['pixel_warning']
                or parent['settings']['ticks']!=list(TICKS)):
            raise ValueError('different detector replay')
        info=dict(landmarks=LANDMARKS,features=FEATURES,quantiles=QUANTILES,train=['fixed','guarded'],
                  excluded=['aircraft','start_s'],missing=-2,quiet=-1)
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(parent)),
                                                       ('settings',json.dumps(info))])
        db.executemany('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',src.execute('SELECT * FROM takes'))
        groups={i:(k,t) for i,k,t in db.execute('SELECT id,aircraft,start_s FROM takes ORDER BY id')}
        train=[i for i, in db.execute("SELECT id FROM takes WHERE rig='fixed' AND profile='guarded' ORDER BY id")]
        if len(set(groups.values()))!=9 or len(train)!=55:
            raise ValueError('changed take grouping')
        for landmark in LANDMARKS:
            stop()
            x={}
            for i,d,buf,sigma in src.execute("""SELECT id,delay,angles,nominal_rad
                                FROM fits JOIN sensors USING(id,landmark) WHERE landmark=?""",(landmark,)):
                v=features(unpack(buf,(480,),'<f8'),TICKS,sigma)
                x[i,d]=v
                db.execute('INSERT INTO traces VALUES (?,?,?,?)',(i,landmark,d,pack(v,'<f8')))
            controls=np.stack([x[i,0] for i in train])
            for f,name in enumerate(FEATURES):
                stop()
                for q in QUANTILES:
                    for group in sorted(set(groups.values())):
                        limit,used=calibrate(controls[:,f],[groups[k] for k in train],group,q)
                        donors=[train[j] for j in used]
                        if any(groups[j]==group for j in donors):
                            raise ValueError('target trajectory in training')
                        for i,g in groups.items():
                            if g!=group:
                                continue
                            key=i,landmark,name,q
                            db.execute('INSERT INTO cutoffs VALUES (?,?,?,?,?,?)',
                                       (*key,limit,json.dumps(donors)))
                            for d in DELAYS:
                                trace=x[i,d][f]
                                if not np.array_equal(trace[:SPLIT],x[i,0][f,:SPLIT],equal_nan=True):
                                    raise ValueError('pre-change data differ')
                                db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?,?)',
                                     (i,landmark,d,name,q,crossing(trace,limit),
                                      int(np.isfinite(trace[SPLIT:]).sum())))
            db.commit()
    if db.execute('SELECT count(*) FROM decisions').fetchone()!=(15000,):
        raise ValueError('incomplete decisions')


def summary(db):
    db.row_factory=sqlite3.Row
    for rig,p in [('fixed','guarded'),('fixed','bundled'),('moving','guarded')]:
        raw=list(db.execute("""SELECT id,landmark,delay,feature,q,first_tick,post_checks,aircraft,start_s
                       FROM decisions JOIN takes USING(id) WHERE rig=? AND profile=? ORDER BY id""",(rig,p)))
        groups={}
        for r in raw:
            groups.setdefault((r['landmark'],r['feature'],r['q'],r['delay']),{})[r['id']]=r
        for (name,feature,q,d),rows in sorted(groups.items()):
            prior=groups[name,feature,q,0]
            if rows.keys()!=prior.keys():
                raise ValueError('unmatched delays')
            def usable(r):
                return r['first_tick']!=-2
            current=[i for i,r in rows.items() if usable(r)]
            paired=[i for i in current if usable(prior[i]) and rows[i]['post_checks'] and prior[i]['post_checks']]
            quiet=[i for i in paired if prior[i]['first_tick']==-1]
            warned=[i for i in quiet if rows[i]['first_tick']>=SPLIT]
            def count(indices):
                return len({(rows[i]['aircraft'],rows[i]['start_s']) for i in indices})
            lag=[(rows[i]['first_tick']-SPLIT)*.1 for i in warned]
            yield dict(rig=rig,profile=p,landmark=name,feature=feature,quantile=q,delay_slots=d,
                       recordings=len(rows),available=len(current),no_score=len(rows)-len(current),
                       control_warning=sum(r['first_tick']>=0 for r in prior.values()),
                       early=sum(0<=r['first_tick']<SPLIT for r in rows.values()),
                       after=sum(r['first_tick']>=SPLIT for r in rows.values()),
                       matched=len(paired),quiet_controls=len(quiet),quiet_passages=count(quiet),
                       new_alerts=len(warned),new_passages=count(warned),missed=len(quiet)-len(warned),
                       median_new_s=round(float(np.median(lag)),4) if lag else None)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','output','csv'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new outputs required')
    files=dict(source=a.source)
    for k in ('heldout_alarm','heldout_study','pixel_warning','turn_study','anchor_comparison','frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    create(a,'heldout_alarm_v1',files,lambda db,stop:run(a,db,stop))
    with read(a.output) as db:
        write(a.csv,list(summary(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
