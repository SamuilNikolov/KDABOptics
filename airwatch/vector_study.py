"""Matched ENU speed, direction, climb and position errors for the optical replay."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np

from .anchor_comparison import write
from .cue_direction import RULES
from .distinct_study import read
from .field_scale import digest
from .frozen_pairs import create
from .moving_audit import px, Q
from .vector_errors import FIELDS, MIN_GROUND_SPEED, common, errors

DDL = """
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,source TEXT,first_slot INTEGER,
 rig TEXT,original_id INTEGER,overlap INTEGER,UNIQUE(rig,source,profile));
CREATE TABLE targets(config TEXT,tick INTEGER,t_s REAL,e REAL,north REAL,up REAL,
 ve REAL,vn REAL,vu REAL,PRIMARY KEY(config,tick)) WITHOUT ROWID;
CREATE TABLE scores(id INTEGER REFERENCES takes,method TEXT,tick INTEGER,
 status TEXT,support INTEGER,""" + ','.join(k+' REAL' for k in FIELDS) + """,
 PRIMARY KEY(id,method,tick)) WITHOUT ROWID;
CREATE VIEW results AS SELECT * FROM scores JOIN takes USING(id);
"""


def evaluate(db,src,axis,take,truth):
    i=take[0]
    db.execute('INSERT INTO takes VALUES ('+','.join(['?']*len(take))+')',take)
    for method in RULES:
        rows=list(src.execute("""SELECT tick,t_s,status,n,e,north,up,ve,vn,vu,
                 along_m,vertical_m,speed_mps FROM epochs
                 WHERE id=? AND method=? ORDER BY tick""",(i,method)))
        if [r[:2] for r in rows]!=list(enumerate(Q)):
            raise ValueError('different epochs')
        estimate=np.asarray([r[4:10] for r in rows],float).reshape(-1,2,3)
        score=errors(estimate,truth,axis)
        if not np.array_equal(np.isfinite(score[:,0]),[r[2]=='supported' for r in rows]):
            raise ValueError('support mismatch')
        check=np.column_stack((score[:,3],score[:,2],(estimate[:,1]-truth[:,1])@axis))
        np.testing.assert_allclose(check,np.asarray([r[10:] for r in rows],float),atol=1.e-7,rtol=0.)
        db.executemany('INSERT INTO scores VALUES ('+','.join(['?']*(len(FIELDS)+5))+')',
            ((i,method,r[0],r[2],r[3],*err.tolist()) for r,err in zip(rows,score,strict=True)))


def replay(a,db,stop):
    db.executescript(DDL)
    with read(a.source) as src:
        ref={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
        own=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (ref['study']!='cue_direction_v1' or list(RULES)!=ref['rules']['methods']
            or any(own[k]!=ref['hashes'][k] for k in ('cue_direction','flight','optics','pixel_audit',
                                                    'moving_audit'))):
            raise ValueError('tracking or scoring code changed')
        axis=px.pair.basis()[0]
        np.testing.assert_allclose(axis,ref['rules']['axis'],atol=1.e-10,rtol=0.)
        db.executemany('INSERT INTO meta VALUES (?,?)', [('parent',json.dumps(ref)),
                       ('angle_floor_mps',json.dumps(MIN_GROUND_SPEED))])
        refs={}
        for n,take in enumerate(src.execute('SELECT * FROM takes ORDER BY id'),1):
            if n%5==1:
                stop()
            config=take[3]
            if config not in refs:
                _,start,actor,_,values=px.reference(config)
                truth=np.stack(values,axis=1)
                refs[config]=(start,actor,truth)
                db.executemany('INSERT INTO targets VALUES (?,?,?,?,?,?,?,?,?)',
                    ((config,k,float(t),*row.reshape(-1).tolist())
                     for k,(t,row) in enumerate(zip(Q,truth,strict=True))))
            start,actor,truth=refs[config]
            if (start,actor)!=(take[7],take[6]):
                raise ValueError('different simulated target')
            evaluate(db,src,axis,take,truth)
            if n%25==0:
                db.commit()
                print('Checked',n,'of 125',flush=True)
        if len(refs)!=11 or db.execute('SELECT count(*) FROM scores').fetchone()!=(114625,):
            raise ValueError('incomplete archive')


def stats(x,position,angle):
    out=dict(available=int(np.isfinite(x[:,0]).sum()),angle_available=int(np.isfinite(x[:,-1]).sum()),
             common=int(position.sum()),angle_common=int(angle.sum()),
             position_ge20=int((x[position,0]>=20.).sum()),
             track_ge5=int((np.abs(x[angle,-2])>=5.).sum()))
    for i,key in enumerate(FIELDS):
        values=np.abs(x[angle if key.endswith('_deg') else position,i])
        if not np.isfinite(values).all():
            raise ValueError('partial score on common set')
        out['mae_'+key]=round(float(values.mean()),6) if len(values) else None
        out['p95_'+key]=round(float(np.quantile(values,.95)),6) if len(values) else None
    return out


def summarize(db):
    # One source is the complete paired exposure sequence, shared across transformations.
    records=list(db.execute('SELECT id,rig,profile,source,config,sky,overlap FROM takes ORDER BY id'))
    meta={}
    by=defaultdict(dict)
    for i,rig,profile,sha,config,sky,overlap in records:
        if meta.setdefault(sha,(config,sky,bool(overlap)))!=(config,sky,bool(overlap)):
            raise ValueError('source metadata changed')
        by[rig,profile][sha]=i
    fixed=('fixed','guarded')
    moving=('moving','guarded')
    bundled=('fixed','bundled')
    if (len(meta)!=55 or by[fixed].keys()!=by[bundled].keys()
            or set(by[moving])!={s for s in meta if meta[s][2]} or len(by[moving])!=15):
        raise ValueError('unexpected paired groups')
    for name,rigs in (('fixed',[fixed]),('moving',[moving]),('silhouette',[bundled]),
                      ('rig_pair',[fixed,moving]),('model_pair',[fixed,bundled])):
        keys=sorted(set.intersection(*(set(by[k]) for k in rigs)))
        choices=[(k,method) for k in rigs for method in (RULES if len(rigs)==1 else ('anchor','cap4'))]
        data=np.empty((len(choices),len(keys),len(Q),len(FIELDS)))
        for j,(k,method) in enumerate(choices):
            for l,source in enumerate(keys):
                rows=list(db.execute('SELECT tick,'+','.join(FIELDS)+
                    ' FROM scores WHERE id=? AND method=? ORDER BY tick',(by[k][source],method)))
                if [r[0] for r in rows]!=list(range(len(Q))):
                    raise ValueError('missing epoch')
                data[j,l]=np.asarray([r[1:] for r in rows],float)
        groups=defaultdict(list)
        for l,key in enumerate(keys):
            config,sky,_=meta[key]
            for group in (('all','all'),('config',config),('sky',sky)):
                groups[group].append(l)
        for (kind,label),indices in groups.items():
            xx=data[:,indices].reshape(len(choices),-1,len(FIELDS))
            position,angle=common(xx)
            for j,((rig,profile),method) in enumerate(choices):
                result=stats(xx[j],position,angle)
                yield dict(comparison=name,group=kind,label=label,rig=rig,profile=profile,
                           method=method,recordings=len(indices),scheduled=xx.shape[1],**result)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','output','csv'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('fresh output required')
    files={'source':a.source}
    for k in ('vector_study','vector_errors','cue_direction','anchor_comparison',
              'moving_audit','pixel_audit','frozen_pairs','pair_trials'):
        files[k]=Path(__file__).with_name(k+'.py')
    for k in ('flight','optics'):
        files[k]=Path(__file__).resolve().parents[1]/(k+'.py')
    create(a,'vector_study_v1',files,lambda db,stop:replay(a,db,stop))
    with read(a.output) as db:
        write(a.csv,list(summarize(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
