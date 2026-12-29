"""Replay optical corrections against stale 1 Hz positions with unchanged timing tags."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import numpy as np

from .absolute_gap import estimate
from .age_provenance_trials import histories
from .bounded_anchor import RULES
from .frozen_pairs import create
from .moving_audit import px,Q
from .persistent_trials import instruments,observations

DELAYS=(0,250,500,1000)
CLOCKS=('unlinked','camera','age','paired','reserve')
DDL="""
CREATE TABLE takes(id INTEGER PRIMARY KEY,profile TEXT,config TEXT,sky TEXT,seed TEXT,start_s REAL,
 source TEXT,UNIQUE(profile,source));
CREATE TABLE support(id INTEGER REFERENCES takes,draw INTEGER,shared INTEGER,both INTEGER,
 PRIMARY KEY(id,draw)) WITHOUT ROWID;
CREATE TABLE windows(id INTEGER,method TEXT,extra_ms INTEGER,clock TEXT,draw INTEGER,
 low_m REAL,high_m REAL,PRIMARY KEY(id,method,extra_ms,clock,draw),
 FOREIGN KEY(id,draw) REFERENCES support) WITHOUT ROWID;
CREATE VIEW matched AS SELECT * FROM windows JOIN support USING(id,draw) JOIN takes USING(id);
"""


def clocks(frame,age):
    """These bounds are identical across all injected delays."""
    paired=frame+age
    return dict(unlinked=(-.55,1.35),camera=(frame-.02,frame+.82),
                age=(age-.60,age+.60),paired=(paired-.07,paired+.07),
                reserve=(paired-.07,paired+1.07))


def hidden(pos,epoch,axis,ms):
    """Extra unreported age affects only the five late positions."""
    if ms not in DELAYS:
        raise ValueError('unknown lag')
    before=epoch[:,5:].ravel()
    delta=(pos(before-ms*.001)-pos(before))@axis
    out=np.zeros_like(epoch,dtype=float)
    out[:,5:]=delta.reshape(epoch[:,5:].shape)
    return out


def process(src,bal,db,row):
    idx,p,config,sky,seed,start_s,source=row
    db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?)',row)
    support=list(bal.execute(f"""SELECT draw,m.{p},m.shared FROM membership m JOIN recordings r USING(id)
                                WHERE source=? AND r.{p}=? ORDER BY draw""",(source,idx)))
    if [r[0] for r in support]!=list(range(256)):
        raise ValueError('missing eligibility data')
    db.executemany('INSERT INTO support VALUES (?,?,?,?)',((idx,*r) for r in support))
    _,start,actor,point,_=px.reference(config)
    axis=px.pair.basis()[0]
    def pos(t):
        return point(t+start)
    t,q,*_=px.pair.replay.randomize('acquisition_v1_'+actor,'evaluation')
    age=histories(len(t))['jitter'][0]
    frame,reading=instruments(t,q,age)
    bounds=clocks(frame,reading)
    if np.any(t[:,:5]>=8.) or np.any(t[:,5:]<=8.):
        raise ValueError('different time split')
    elapsed=Q[q]-t+age
    for name,(low,high) in bounds.items():
        if (np.any(elapsed<low-1e-8) or np.any(elapsed>high+1e-8)
                or name=='reserve' and np.any(elapsed+1>high+1e-8)):
            raise ValueError('invalid nominal timing envelope')
    shifts={ms:hidden(pos,t-age,axis,ms) for ms in DELAYS}
    for method in RULES:
        rows=src.execute("""SELECT e,north,up,ve,vn,vu FROM epochs
               WHERE id=? AND method=? ORDER BY tick""",(idx,method)).fetchall()
        x=np.array(rows,float).reshape(len(Q),2,3)
        times,active,speed,residual,*_=observations((x,np.zeros(len(Q),bool),None),actor,pos,axis)
        np.testing.assert_array_equal(times,t)
        expected=np.array(src.execute("""SELECT low_m,high_m FROM draws
               WHERE id=? AND method=? ORDER BY draw""",(idx,method)).fetchall(),float)
        if expected.shape!=(256,2):
            raise ValueError('incomplete control')
        inputs=np.stack([residual+shifts[ms] for ms in DELAYS])
        for clock,(lo,hi) in bounds.items():
            late=estimate(inputs,speed,t,active,lo,hi).late
            ends=np.stack([late.lower,late.upper],axis=-1)
            np.testing.assert_array_equal(np.isfinite(ends),np.broadcast_to(np.isfinite(expected),ends.shape))
            if clock=='paired':
                np.testing.assert_allclose(ends[0],expected,atol=1e-6,rtol=0,equal_nan=True)
            db.executemany('INSERT INTO windows VALUES (?,?,?,?,?,?,?)',
                ((idx,method,ms,clock,j,float(a),float(b)) if ok else (idx,method,ms,clock,j,None,None)
                 for ms,batch,mask in zip(DELAYS,ends,late.eligible,strict=True)
                 for j,((a,b),ok) in enumerate(zip(batch,mask,strict=True))))


def run(a,db,stop):
    db.executescript(DDL)
    src=sqlite3.connect(a.positions.resolve().as_uri()+'?mode=ro',uri=True)
    bal=sqlite3.connect(a.balance.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        parent={k:json.loads(v) for k,v in bal.execute('SELECT * FROM meta')}
        sha=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (parent['study']!='balanced_anchor_v1' or parent['parent']!=sha['positions']
                or any(parent['metadata']['hashes'][k]!=sha[k] for k in
                    ('moving_audit','persistent_trials','absolute_gap','flight','optics','pixel_audit'))):
            raise ValueError('input mismatch')
        db.execute("INSERT INTO meta VALUES ('lineage',?)",(json.dumps(parent),))
        db.execute("INSERT INTO meta VALUES ('conditions',?)",
                   (json.dumps(dict(clocks=CLOCKS,extra_ms=DELAYS,methods=RULES)),))
        rows=list(src.execute('SELECT id,profile,config,sky,seed,start_s,source FROM takes ORDER BY id'))
        if len(rows)!=110 or {r[1] for r in rows}!={'guarded','bundled'}:
            raise ValueError('source shape')
        for n,row in enumerate(rows,1):
            stop()
            process(src,bal,db,row)
            if n%10==0:
                db.commit()
                print('Verified',n,'recordings',flush=True)
        if db.execute('SELECT count(*) FROM windows').fetchone()!=(3379200,):
            raise ValueError('unexpected schedule')
    finally:
        src.close()
        bal.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('positions','balance','output'):
        p.add_argument(key,type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    files=dict(positions=a.positions,balance=a.balance,code=Path(__file__))
    for key in ('bounded_anchor','moving_audit','persistent_trials','absolute_gap','pixel_audit',
                'age_provenance_trials','frozen_pairs','timing_hints','age_interval'):
        files[key]=Path(__file__).with_name(key+'.py')
    for key in ('flight','optics'):
        files[key]=Path(__file__).resolve().parents[1]/(key+'.py')
    create(a,'freshness_anchor_v1',files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
