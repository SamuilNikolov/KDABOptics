"""Replay the optical fit on exact exposure indices and compare to the original archives."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

import numpy as np

from .anchor_comparison import write
from .bounded_anchor import apply
from .consistency_study import masks
from .distinct_study import read
from .field_scale import digest
from .fit_consistency import RULES, assess
from .frozen_pairs import create
from .grid_fit import window
from .stereo_stream import causal
from .vector_errors import FIELDS, errors

DDL="""
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,source TEXT,first_slot INTEGER,
 rig TEXT,original_id INTEGER,overlap INTEGER,UNIQUE(rig,source,profile));
CREATE TABLE fits(id INTEGER REFERENCES takes,tick INTEGER,slot INTEGER,prior TEXT,status TEXT,
 n INTEGER,dropped INTEGER,position_change_m REAL,velocity_change_mps REAL,
 e REAL,north REAL,up REAL,ve REAL,vn REAL,vu REAL,old_keep INTEGER,keep INTEGER,
 old_short INTEGER,short INTEGER,PRIMARY KEY(id,tick)) WITHOUT ROWID;
CREATE TABLE scores(id INTEGER,tick INTEGER,old_m REAL,old_speed_mps REAL,
 """+','.join(k+' REAL' for k in FIELDS)+""",PRIMARY KEY(id,tick),
 FOREIGN KEY(id,tick) REFERENCES fits) WITHOUT ROWID;
CREATE VIEW results AS SELECT * FROM takes JOIN fits USING(id) JOIN scores USING(id,tick);
"""


def one(db,src,scorer,take,axis):
    i=take[0]
    db.execute('INSERT INTO takes VALUES ('+','.join('?'*len(take))+')',take)
    cues=np.asarray(src.execute('SELECT slot,x,y,z,dx,dy,dz FROM cues WHERE id=? ORDER BY slot',
                                 (i,)).fetchall(),float).reshape(-1,7)
    slots=cues[:,0].astype(int)
    points=apply(cues[:,1:4],cues[:,1:4]+cues[:,4:7],'cap4')
    rows=list(src.execute("""SELECT tick,t_s,status,n,e,north,up,ve,vn,vu FROM epochs
                           WHERE id=? AND method='cap4' ORDER BY tick""",(i,)))
    if [r[0] for r in rows]!=list(range(131)):
        raise ValueError('incomplete epochs')
    states=np.full((131,2,3),np.nan)
    for j,t,prior,n,*old in rows:
        s=round(t*30.)
        dt,x=window(slots,points,s)
        if len(dt)!=n or s!=45+3*j:
            raise ValueError('unexpected window')
        status=prior
        dx=dv=None
        old_keep=old_short=keep=short=0
        dropped=None
        if prior in ('supported','fit_rejected'):
            used=(slots>=s-60)&(slots<=s)
            absolute=slots[used]/30.
            now=s/30.
            dropped=int(((absolute-now)<-2.).sum())
            a=causal(absolute,x,now)
            b=causal(dt,x,0.)
            if (a is not None)!=(prior=='supported'):
                raise ValueError('original support changed')
            if a is not None:
                np.testing.assert_allclose(a.ravel(),old,atol=1.e-7,rtol=0.)
                old_keep,old_short=masks(assess(absolute,x,now))
            status='fit_rejected' if b is None else 'supported'
            if b is not None:
                states[j]=b
                q=assess(dt,x,0.)
                if q.used!=n:
                    raise ValueError('lost exact boundary')
                keep,short=masks(q)
                if a is not None:
                    dx,dv=np.linalg.norm(a-b,axis=1)
        elif prior not in ('no_image','sparse','no_track','before_lock'):
            raise ValueError('unknown acquisition status')
        db.execute('INSERT INTO fits VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
              (i,j,s,prior,status,n,dropped,dx,dv,*states[j].ravel().tolist(),old_keep,keep,old_short,short))
    # Attach independent trajectory truth once both estimates and veto masks are fixed.
    target=np.asarray(scorer.execute('''SELECT e,north,up,ve,vn,vu FROM targets
                        WHERE config=? ORDER BY tick''',(take[3],)).fetchall()).reshape(131,2,3)
    baseline=list(scorer.execute("""SELECT tick,status,position_m,ground_speed_mps FROM scores
                             WHERE id=? AND method='cap4' ORDER BY tick""",(i,)))
    if [(j,k) for j,k,_,_ in baseline]!=[(r[0],r[2]) for r in rows]:
        raise ValueError('unmatched truth')
    values=errors(states,target,axis)
    db.executemany('INSERT INTO scores VALUES ('+','.join('?'*(4+len(FIELDS)))+')',
                   ((i,j,d,v,*values[j].tolist()) for j,_,d,v in baseline))


def run(a,db,stop):
    db.executescript(DDL)
    with read(a.source) as src,read(a.vectors) as scorer:
        def meta(c):
            return {k:json.loads(v) for k,v in c.execute('SELECT * FROM meta')}
        parent,ref,own=meta(src),meta(scorer),meta(db)['hashes']
        if (parent['study']!='cue_direction_v1' or ref['study']!='vector_study_v1'
                or ref['hashes']['source']!=own['source']
                or any(parent['hashes'][k]!=own[k] for k in ('bounded_anchor','stereo_stream'))
                or ref['hashes']['vector_errors']!=own['vector_errors']):
            raise ValueError('wrong input archives')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(parent)),
                      ('rules',json.dumps(RULES)),('method',json.dumps('cap4'))])
        axis=np.asarray(parent['rules']['axis'])
        for k,take in enumerate(src.execute('SELECT * FROM takes ORDER BY id'),1):
            if k%5==1:
                stop()
            one(db,src,scorer,take,axis)
            if k%25==0:
                db.commit()
                print('Verified',k,'of 125',flush=True)
    if db.execute('SELECT count(*),count(old_m),sum(dropped) FROM results').fetchone()[:2]!=(16375,8498):
        raise ValueError('incomplete study')


def summary(db):
    db.row_factory=sqlite3.Row
    for rig,profile in db.execute('SELECT DISTINCT rig,profile FROM takes ORDER BY rig,profile'):
        rows=list(db.execute('SELECT * FROM results WHERE rig=? AND profile=? ORDER BY id,tick',(rig,profile)))
        for subset in ['all']+sorted({r['sky'] for r in rows}|{r['config'] for r in rows}):
            items=[r for r in rows if subset in ('all',r['sky'],r['config'])]
            shared=[r for r in items if r['position_change_m'] is not None]
            def stat(name,f=np.mean):
                a=[abs(r[name]) for r in shared]
                return round(float(f(a)),8) if a else None
            bit=1<<RULES.index(('scatter',10.))
            yield dict(rig=rig,profile=profile,subset=subset,scheduled=len(items),
                attempted=sum(r['dropped'] is not None for r in items),
                old_omitted=sum(r['dropped']==1 for r in items),
                old_supported=sum(r['prior']=='supported' for r in items),shared=len(shared),
                gained=sum(r['old_m'] is None and r['position_m'] is not None for r in items),
                lost=sum(r['old_m'] is not None and r['position_m'] is None for r in items),
                changed=sum(r['position_change_m']>1.e-6 for r in shared),
                shifted_m=sum(r['position_change_m']>=1. for r in shared),
                max_shift_m=stat('position_change_m',max),max_velocity_mps=stat('velocity_change_mps',max),
                quality_changed=sum((r['old_keep'],r['old_short'])!=(r['keep'],r['short']) for r in shared),
                scatter10_changed=sum(bool((r['old_keep']^r['keep'])&bit) for r in shared),
                old_position_m=stat('old_m'),position_m=stat('position_m'),
                old_speed_mps=stat('old_speed_mps'),speed_mps=stat('ground_speed_mps'),
                old_large=sum(r['old_m']>=20. for r in shared),large=sum(r['position_m']>=20. for r in shared))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','vectors','output','csv'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('fresh output required')
    files=dict(source=a.source,vectors=a.vectors)
    for k in ('grid_fit','grid_fit_study','bounded_anchor','stereo_stream','anchor_comparison',
              'vector_errors','consistency_study','fit_consistency','frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    create(a,'grid_fit_v1',files,lambda db,stop:run(a,db,stop))
    with read(a.output) as db:
        write(a.csv,list(summary(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
