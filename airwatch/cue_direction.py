"""Cross-check a frozen image correction against a second point on the same boxes."""
import argparse
from contextlib import ExitStack,closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import numpy as np

from optics import lens_from_record
from . import bounded_anchor as bounded
from .anchor_study import optional,px,Q,smooth
from .frozen_pairs import create
from .queue_deadlines import compare

RULES=('anchor','cap4','center_x','agree','minimum','axis','blend')
DDL="""
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,source TEXT,first_slot INTEGER,
 rig TEXT,original_id INTEGER,overlap INTEGER,UNIQUE(rig,original_id));
CREATE TABLE cues(id INTEGER REFERENCES takes,slot INTEGER,x REAL,y REAL,z REAL,
 dx REAL,dy REAL,dz REAL,cx REAL,cy REAL,cz REAL,learned_m REAL,center_m REAL,
 same_sign INTEGER,PRIMARY KEY(id,slot)) WITHOUT ROWID;
"""+bounded.DDL[bounded.DDL.index('CREATE TABLE epochs'):]


def corrections(base,learned,center,axis):
    """Use measured geometry only. The second cue is correlated with the first."""
    u=np.asarray(axis,float)
    if (u.shape!=(3,) or not np.isclose(u@u,1.,rtol=0,atol=1.e-8)
            or base.shape!=center.shape or not np.isfinite(center).all()):
        raise ValueError('invalid axis or alternate points')
    capped=bounded.apply(base,learned,'cap4')
    delta=capped-base
    a=delta@u
    b=(center-base)@u
    same=(a*b>0.)&(np.abs(a)>1.e-8)&(np.abs(b)>1.e-8)
    weight=np.where(same,np.minimum(1.,np.abs(b)/np.maximum(np.abs(a),1.e-8)),0.)
    return dict(anchor=base,cap4=capped,center_x=center,
        agree=base+delta*same[:,None],minimum=base+delta*weight[:,None],
        axis=base+(weight*a)[:,None]*u,blend=.5*(capped+center)),a,b,same


def rays(conn,i,kind,meta,slots,control):
    sensors=[lens_from_record(meta,j,True) for j in range(2)]
    vectors=[]
    table='measurements' if kind=='moving' else 'annotations'
    for eye,lens in enumerate(sensors):
        rows=np.array(conn.execute(f"""SELECT slot,ax,ay,cx,visible,nearby FROM {table}
                              WHERE id=? AND eye=? ORDER BY slot""",(i,eye)).fetchall(),float).reshape(-1,6)
        if not np.array_equal(rows[:,0],slots) or not rows[:,4:].all():
            raise ValueError('different pairs or a scoring flag needs explicit treatment')
        view=[]
        for xy in (rows[:,[1,2]],rows[:,[3,2]]):
            if len(slots):
                v,ok=lens.rays(xy)
                if not ok.all():
                    raise ValueError('invalid measurement')
                view.append(v)
        vectors.append(view)
    if not len(slots):
        return control.copy()
    points=[]
    for u,v in zip(*vectors,strict=True):
        hits=px.pair.intersect(sensors[0].eye,u,sensors[1].eye,v)
        if not hits.valid.all():
            raise ValueError('invalid intersection')
        points.append(hits.midpoint)
    np.testing.assert_allclose(points[0],control,rtol=0,atol=1.e-7)
    return points[1]


def replay(db,ref,archive,other,kind,take,overlap):
    i,cohort,k,config,sky,profile,actor,t0,seed,sha,first=take
    idx=db.execute('INSERT INTO takes VALUES (NULL,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (*take[1:],kind,i,int(sha in overlap))).lastrowid
    data=np.asarray(ref.execute("""SELECT slot,x,y,z,dx,dy,dz FROM motion WHERE id=? ORDER BY slot""",
                                 (i,)).fetchall(),float).reshape(-1,7)
    slots=data[:,0].astype(int)
    base=data[:,1:4]
    learned=base+data[:,4:7]
    if kind=='fixed':
        row=archive.execute('SELECT source,lens FROM takes WHERE id=?',(i,)).fetchone()
        if row[0]!=sha:
            raise ValueError('wrong recording')
        meta=json.loads(row[1])
        available={s for s, in archive.execute("SELECT slot FROM slots WHERE id=? AND status!='no_image'",(i,))}
    else:
        cameras=json.loads(ref.execute("SELECT lens FROM inputs WHERE id=?",(i,)).fetchone()[0])
        meta=dict(edge=1280,cameras=cameras)
        available={s for s, in archive.execute("""SELECT slot FROM slots WHERE sha=? AND mode='similarity'
                        AND reason!='no_image'""",(sha,))}
    center=rays(ref if kind=='moving' else archive,i,kind,meta,slots,base)
    axis=px.pair.basis()[0]
    outputs,a,b,same=corrections(base,learned,center,axis)
    db.executemany('INSERT INTO cues VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
        ((idx,int(s),*map(float,row[1:]),*map(float,c),float(l),float(r),int(ok))
         for s,row,c,l,r,ok in zip(slots,data,center,a,b,same,strict=True)))
    _,start,target,point,truth=px.reference(config)
    if (start,target)!=(t0,actor):
        raise ValueError('different scorer')
    def pos(t):
        return point(t+start)
    valid=np.ones(len(slots),bool)
    for method,positions in outputs.items():
        states,status=smooth(slots,positions,valid,available,first)
        values=[]
        for tick,((reason,n),t) in enumerate(zip(status,Q,strict=True)):
            p,v=states[tick]
            err=p-truth[0][tick]
            sample=(*p,*v,err@axis,err[2],(v-truth[1][tick])@axis)
            values.append((idx,method,tick,float(t),reason,n,*map(optional,sample)))
        db.executemany('INSERT INTO epochs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',values)
        draws=list(compare((states,np.zeros(len(Q),bool),None),actor,pos,axis))
        if method in ('anchor','cap4'):
            bounded.verify(ref,i,method,states,draws)
        elif kind=='fixed' and method=='center_x':
            bounded.verify(other,i,method,states,draws)
        db.executemany('INSERT INTO draws VALUES (?,?,?,?,?,?,?,?,?,?)',((idx,method,*r) for r in draws))


def run(a,db,stop):
    db.executescript(DDL)
    with ExitStack() as stack:
        def read(path):
            return stack.enter_context(closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)))
        fixed,moving,pairs,points,projective=map(read,(a.fixed,a.moving,a.pairs,a.points,a.projective))
        def meta(conn):
            return {k:json.loads(v) for k,v in conn.execute('SELECT * FROM meta')}
        x,y=map(meta,(fixed,moving))
        hashes=meta(db)['hashes']
        if (x['study']!='bounded_anchor_v1' or y['study']!='rotating_anchor_v1' or
            x['hashes']['pairs']!=hashes['pairs'] or x['hashes']['study']!=hashes['points']
            or y['hashes']['training']!=hashes['points'] or y['hashes']['source']!=hashes['projective']
            or any(x['hashes'][k]!=hashes[k] or y['hashes'][k]!=hashes[k] for k in
                   ('flight','optics','queue_deadlines','anchor_study','stereo_stream'))):
            raise ValueError('different controls, camera or trajectory')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('fixed',json.dumps(x)),('moving',json.dumps(y)),
            ('rules',json.dumps(dict(methods=RULES,axis=px.pair.basis()[0].tolist(),cap_m=4.)))])
        overlap={r[0] for r in moving.execute('SELECT source FROM takes')}
        existing={r[0] for r in fixed.execute('SELECT source FROM takes')}
        if not overlap<=existing or len(overlap)!=15 or len(existing)!=55:
            raise ValueError('incorrect source overlap')
        for ref,archive,rig in ((moving,projective,'moving'),(fixed,pairs,'fixed')):
            for i,take in enumerate(ref.execute('SELECT * FROM takes ORDER BY id'),1):
                stop()
                replay(db,ref,archive,points,rig,take,overlap)
                if i%5==0:
                    db.commit()
                    print(rig,i,flush=True)
    for name,n in [('takes',125),('cues',32810),('epochs',125*131*len(RULES)),('draws',125*256*len(RULES))]:
        if db.execute('SELECT count(*) FROM '+name).fetchone()!=(n,):
            raise ValueError('unexpected '+name+' count')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('fixed','moving','pairs','points','projective','output'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    files={k:getattr(a,k) for k in ('fixed','moving','pairs','points','projective')}
    for k in ('cue_direction','bounded_anchor','anchor_study','stereo_stream','pair_motion',
              'queue_deadlines','absolute_gap','persistent_trials','moving_audit','pixel_audit','frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    for k in ('flight','optics'):
        files[k]=Path(__file__).resolve().parents[1]/(k+'.py')
    create(a,'cue_direction_v1',files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
