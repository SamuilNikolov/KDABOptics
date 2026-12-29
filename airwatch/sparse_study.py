"""Replay timing outages against the same measured receiver joins."""
import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import numpy as np

from .frozen_pairs import create
from .receipt_clock import PROFILES
from .sparse_epochs import RULES,FAULTS,estimate,readings

DDL="""
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 aircraft TEXT,start_s REAL,source TEXT UNIQUE,seed TEXT,variant INTEGER);
CREATE TABLE support(id INTEGER REFERENCES takes,draw INTEGER,early INTEGER,late INTEGER,reason TEXT,
 PRIMARY KEY(id,draw)) WITHOUT ROWID;
CREATE TABLE arms(arm INTEGER PRIMARY KEY,pattern TEXT,fault TEXT,method TEXT,
 UNIQUE(pattern,fault,method));
CREATE TABLE intervals(id INTEGER,arm INTEGER REFERENCES arms,draw INTEGER,tags INTEGER,
 low_m REAL,high_m REAL,PRIMARY KEY(id,arm,draw),
 FOREIGN KEY(id,draw) REFERENCES support) WITHOUT ROWID;
CREATE VIEW results AS SELECT * FROM intervals JOIN support USING(id,draw)
 JOIN arms USING(arm) JOIN takes USING(id);
"""


def replay(db,src,take,arms):
    i=take[0]
    variant=take[-1]
    db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?,?)',take)
    raw=list(src.execute("""SELECT draw,early,late,reason FROM histories WHERE variant=? ORDER BY draw""",
                         (variant,)))
    if [r[0] for r in raw]!=list(range(256)):
        raise ValueError('missing histories')
    db.executemany('INSERT INTO support VALUES (?,?,?,?,?)',((i,*r) for r in raw))
    selection=np.array([r[3]=='ready' for r in raw])
    obs=list(src.execute("""SELECT draw,j,status='used',speed_mps,residual_m,relative_s,
             primary_s,age_s,age_jitter,missing_draw,extra500_m,extra1000_m
             FROM observations WHERE variant=? AND j>=5 ORDER BY draw,j""",(variant,)))
    if [r[:2] for r in obs]!=[(k,j) for k in range(256) for j in range(5,10)]:
        raise ValueError('wrong packet order')
    data=np.asarray([r[2:] for r in obs],float).reshape(256,5,-1)
    if not np.array_equal(data[:,:,0].sum(1),[r[2] for r in raw]):
        raise ValueError('late counts changed')
    used,v,d,frame,p,age,z,prob,half,whole=data[selection].transpose(2,0,1)
    used=used.astype(bool)
    for pattern,times in PROFILES.items():
        extra=np.asarray(times)*.001
        delta=d+np.where(extra==1.,whole,np.where(extra==.5,half,0.))
        for condition in FAULTS:
            tag=readings(age,extra,z,prob,used,condition)
            count,answers=estimate(delta,v,used,frame,p,tag)
            for rule,bounds in answers.items():
                arm=arms[pattern,condition,rule]
                results=np.full((256,3),np.nan)
                results[selection]=np.column_stack([count,bounds])
                if condition=='sparse' and rule in ('reserve','prefer3'):
                    label='partial' if rule=='reserve' else 'prefer'
                    ref=np.array(src.execute("""SELECT tagged,low_m,high_m FROM calls JOIN arms USING(arm)
                        WHERE variant=? AND profile_name=? AND clock=? ORDER BY draw""",
                        (variant,pattern,label)).fetchall(),float)
                    if not np.isnan(ref[~selection,1:]).all():
                        raise ValueError('parent missingness changed')
                    np.testing.assert_allclose(ref[selection],results[selection],atol=1.e-7,rtol=0.)
                db.executemany('INSERT INTO intervals VALUES (?,?,?,?,?,?)',
                    ((i,arm,j,int(n),float(a),float(b)) if selection[j] else (i,arm,j,None,None,None)
                     for j,(n,a,b) in enumerate(results)))


def run(a,db,stop):
    db.executescript(DDL)
    with closing(sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)) as src:
        meta={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
        if meta['study']!='receipt_study_v1' or meta['settings']['profiles_ms']!={k:list(v) for k,v in PROFILES.items()}:
            raise ValueError('wrong comparison or delays')
        config=dict(method='cap4',queue='one',budget='wait50',faults=FAULTS,rules=RULES,
                    late_age_perturbation_s=.5,unit='seconds and metres')
        db.executemany('INSERT INTO meta VALUES (?,?)',[
            ('parent',json.dumps(meta)),('conditions',json.dumps(config))])
        arms={(p,f,m):db.execute('INSERT INTO arms VALUES (NULL,?,?,?)',(p,f,m)).lastrowid
              for p in PROFILES for f in FAULTS for m in RULES}
        rows=list(src.execute("""SELECT id,cohort,take_id,config,sky,aircraft,start_s,source,seed,variant
            FROM takes JOIN paths USING(id) JOIN variants USING(path)
            WHERE method='cap4' AND queue='one' AND budget='wait50' ORDER BY id"""))
        if len(rows)!=15:
            raise ValueError('missing sources')
        for r in rows:
            stop()
            replay(db,src,r,arms)
            db.commit()
        if db.execute('SELECT count(*) FROM intervals').fetchone()!=(576000,):
            raise ValueError('incomplete schedule')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','output'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    names=('sparse_epochs','sparse_study','receipt_clock','receipt_study','timing_hints','frozen_pairs')
    files={k:Path(__file__).with_name(k+'.py') for k in names}
    create(a,'sparse_epochs_v1',dict(files,source=a.source),lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
