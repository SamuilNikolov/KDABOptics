"""Test masked state-epoch changes and recovery on the same 1 Hz stereo replays."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import numpy as np

from .age_break import RULES,methods
from .epoch_witness import TAGS,secondary
from .frozen_pairs import create
from .moving_audit import Q
from .timing_hints import median

PATTERNS=dict(nominal=(0,)*5,step500=(500,)*5,change500=(0,0,500,500,500),
    change1000=(0,0,1000,1000,1000),recovery=(1000,1000,0,0,0),
    pulse=(0,1000,1000,1000,0),alternating=(0,1000,0,1000,0))
QUALITIES=('fine','sparse','cut','edges','shared')
DDL="""
CREATE TABLE matched(id INTEGER,draw INTEGER,profile TEXT,config TEXT,sky TEXT,seed TEXT,
 start_s REAL,both INTEGER,PRIMARY KEY(id,draw)) WITHOUT ROWID;
CREATE TABLE tests(test INTEGER PRIMARY KEY,pattern TEXT,quality TEXT,rule TEXT,
 UNIQUE(pattern,quality,rule));
CREATE TABLE decisions(test INTEGER REFERENCES tests,id INTEGER,draw INTEGER,
 tags INTEGER,splits INTEGER,status INTEGER,low_m REAL,high_m REAL,exact_time_m REAL,
 PRIMARY KEY(test,id,draw),FOREIGN KEY(id,draw) REFERENCES matched) WITHOUT ROWID;
CREATE VIEW trials AS SELECT * FROM decisions JOIN tests USING(test) JOIN matched USING(id,draw);
"""


def measured(age,delay,jitter,prob,kind):
    if kind!='edges':
        return secondary(age,delay,jitter,prob,kind)
    observed=secondary(age,delay,jitter,prob,'fine')
    observed[:,1:4]=np.nan
    return observed


def verify(src,pattern,quality,rule,out):
    trial=src.execute('SELECT run FROM runs WHERE pattern=? AND quality=? AND rule=?',
                      (pattern,quality,rule)).fetchone()
    if trial is None:
        return 0
    old=np.asarray(src.execute("""SELECT count_tags,status,low_m,high_m FROM results WHERE run=?
                     ORDER BY id,draw""",trial).fetchall(),float)
    np.testing.assert_allclose(np.column_stack([out.tagged,out.status,out.lower_m,out.upper_m]),
                               old,rtol=0,atol=1.e-7,equal_nan=True)
    return 1


def process(src,db,stop):
    rows=list(src.execute("""SELECT id,draw,profile,config,sky,seed,start_s,both
            FROM histories JOIN takes USING(id) WHERE shared=1 ORDER BY id,draw"""))
    db.executemany('INSERT INTO matched VALUES (?,?,?,?,?,?,?,?)',rows)
    ids=np.array([r[:2] for r in rows])
    samples=np.asarray(src.execute("""SELECT s.* FROM samples s JOIN histories USING(id,draw)
            WHERE shared=1 ORDER BY id,draw,j""").fetchall(),float).reshape(len(ids),5,17)
    if (len(ids)!=11654 or not np.array_equal(samples[:,:,:2],np.repeat(ids[:,None,:],5,1))
            or not np.all(samples[:,:,2]==np.arange(5))):
        raise ValueError('unpaired samples')
    _,_,_,t,tick,_,used,speed,residual,frame,age,primary,z,prob,_,lag500,lag1000=samples.transpose(2,0,1)
    used=used.astype(bool)
    if not np.all(np.diff(t,axis=-1)>0) or (used.sum(-1)<3).any():
        raise ValueError('invalid source timeline')
    trial=verified=0
    for pattern,profile in PATTERNS.items():
        ms=np.array(profile)
        delay=ms*.001
        delta=residual+np.where(ms==1000,lag1000,np.where(ms==500,lag500,0.))
        for quality in QUALITIES:
            stop()
            witness=measured(age,delay,z,prob,quality)
            estimates,valid=methods(delta,speed,used,frame,primary,witness,TAGS.get(quality,.05))
            # The simulator's timing enters only the audit after the decision.
            reference=delta+speed*(Q[tick.astype(int)]-t+age+delay)
            complete=median(reference,used)
            tagged=median(reference,used&np.isfinite(witness))
            for name in RULES:
                out=estimates[name]
                verified+=verify(src,pattern,quality,name,out)
                direct=(name=='tagged')|((name in ('prefer_tags','prefer_split'))&(out.tagged>=3))
                target=np.where(out.status==0,np.where(direct,tagged,complete),np.nan)
                if (not np.array_equal(np.isfinite(target),out.status==0) or
                        not np.array_equal(np.isfinite(out.lower_m),np.isfinite(target)) or
                        not np.array_equal(np.isfinite(out.upper_m),np.isfinite(target))):
                    raise ValueError('unmatched reference')
                if quality!='shared' and (name in ('reserve','tagged','prefer_tags') or
                        name in ('split','prefer_split') and np.count_nonzero(np.diff(ms))<=1):
                    if np.any((out.lower_m>target+1.e-6)|(out.upper_m<target-1.e-6)):
                        raise ValueError('timing envelope missed covered history')
                trial+=1
                db.execute('INSERT INTO tests VALUES (?,?,?,?)',(trial,pattern,quality,name))
                db.executemany('INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?,?)',
                   ((trial,r[0],r[1],int(n),int(v),int(k),float(a),float(b),float(x))
                     for r,n,v,k,a,b,x in zip(rows,out.tagged,valid,out.status,out.lower_m,
                                             out.upper_m,target,strict=True)))
            db.commit()
        print('Scored',pattern,'trials',trial,flush=True)
    if trial!=210 or verified!=48 or db.execute('SELECT count(*) FROM decisions').fetchone()[0]!=trial*len(ids):
        raise ValueError('missing arms or controls')


def run(a,db,stop):
    db.executescript(DDL)
    src=sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        meta={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
        hashes=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (meta['study']!='epoch_witness_v1' or meta['hashes']['code']!=hashes['epoch_witness']
                or any(meta['hashes'][k]!=hashes[k] for k in ('source_window','moving_audit','timing_hints'))):
            raise ValueError('input mismatch')
        db.execute("INSERT INTO meta VALUES ('lineage',?)",(json.dumps(meta),))
        db.execute("INSERT INTO meta VALUES ('design',?)",(json.dumps(dict(patterns_ms=PATTERNS,
            quality=QUALITIES,rules=RULES,query_times_s=Q.tolist(),units='metres')),))
        process(src,db,stop)
    finally:
        src.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source','output'):
        p.add_argument(key,type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    files=dict(source=a.source,code=Path(__file__))
    for key in ('age_break','source_window','epoch_witness','moving_audit','timing_hints','frozen_pairs'):
        files[key]=Path(__file__).with_name(key+'.py')
    create(a,'age_break_v1',files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
