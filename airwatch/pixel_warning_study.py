"""Evaluate synchronization evidence from matched image landmarks on fixed and moving rigs."""
import argparse
from datetime import datetime
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .frozen_pairs import create
from .pixel_warning import CODES, DELAYS, LEVELS, ONSET, POINTS, RULES, TICKS, analyze, lag
from .rotating_anchor import restore
from .turn_study import pack,unpack
from .vector_errors import FIELDS, errors

DDL="""
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,source TEXT,first_slot INTEGER,
 rig TEXT,original_id INTEGER,overlap INTEGER,UNIQUE(rig,source,profile));
CREATE TABLE sensors(id INTEGER REFERENCES takes,landmark TEXT,calibration TEXT,rays BLOB,
 nominal_rad REAL,PRIMARY KEY(id,landmark)) WITHOUT ROWID;
CREATE TABLE fits(id INTEGER,landmark TEXT,delay INTEGER,angles BLOB,states BLOB,status BLOB,
 PRIMARY KEY(id,landmark,delay),FOREIGN KEY(id,landmark) REFERENCES sensors) WITHOUT ROWID;
CREATE TABLE decisions(id INTEGER,landmark TEXT,delay INTEGER,mode TEXT,rule TEXT,n INTEGER,
 center_rad REAL,scale_rad REAL,counts BLOB,scores BLOB,warnings BLOB,
 PRIMARY KEY(id,landmark,delay,mode,rule),FOREIGN KEY(id,landmark,delay) REFERENCES fits) WITHOUT ROWID;
CREATE TABLE scores(id INTEGER,landmark TEXT,delay INTEGER,metrics BLOB,
 PRIMARY KEY(id,landmark,delay),FOREIGN KEY(id,landmark,delay) REFERENCES fits) WITHOUT ROWID;
"""


def sensors(db,take,moving,fixed,models):
    i,_,_,_,_,profile,_,_,seed,sha,first,rig,k,_=take
    if rig=='moving':
        archive=moving
        table='measurements'
        camera,a,b=archive.execute('SELECT lens,fold_a,fold_b FROM inputs WHERE id=?',(k,)).fetchone()
        calibration=dict(edge=1280,cameras=json.loads(camera))
        folds=[a,b]
    else:
        archive=fixed
        table='pairs'
        calibration=json.loads(archive.execute('SELECT lens FROM takes WHERE id=?',(k,)).fetchone()[0])
        folds=[r[0] for r in models.execute('''SELECT calibration FROM folds WHERE profile=?
                        AND seed=? AND n_seeds=4 ORDER BY eye''',(profile,seed))]
    if archive.execute('SELECT source,first_slot FROM takes WHERE id=?',(k,)).fetchone()!=(sha,first):
        raise ValueError('wrong source or acquisition')
    lenses=[lens_from_record(calibration,j,True) for j in range(2)]
    if len(folds)!=2 or any(l.model!=1 for l in lenses):
        raise ValueError('wrong reference geometry')
    nominal=.5*float(np.hypot(1./lenses[0].f,1./lenses[1].f))
    eyes=np.stack([l.eye for l in lenses])
    rays={name:np.full((2,480,3),np.nan) for name in POINTS}
    previous=None
    for j,lens in enumerate(lenses):
        data=np.asarray(archive.execute(f'''SELECT slot,ax,ay,cx,cy,width,height FROM {table}
                         WHERE id=? AND eye=? ORDER BY slot''',(k,j)).fetchall(),float).reshape(-1,7)
        slots=data[:,0].astype(int)
        if ((slots<0).any() or (slots>=480).any() or
                previous is not None and not np.array_equal(slots,previous)):
            raise ValueError('unmatched detections')
        previous=slots
        estimator=restore(folds[j])
        for name in POINTS:
            if not len(slots):
                continue
            xy=estimator.predict(data[:,1:],lens,name)
            direction,valid=lens.rays(xy)
            valid&=((xy>=-.5)&(xy<[lens.w-.5,lens.h-.5])).all(1)
            rays[name][j,slots[valid]]=direction[valid]
    for name,x in rays.items():
        db.execute('INSERT INTO sensors VALUES (?,?,?,?,?)',
                   (i,name,json.dumps(calibration),pack(x,'<f8'),nominal))
    return eyes,nominal,rays


def process(db,take,moving,fixed,models):
    i,first=take[0],take[10]
    db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',take)
    eyes,nominal,rays=sensors(db,take,moving,fixed,models)
    for name,(u,v) in rays.items():
        for delay in DELAYS:
            key=i,name,delay
            angle,n,settings,decisions,states,status=analyze(eyes,u,lag(v,delay),first,nominal)
            if not np.array_equal(status==0,np.isfinite(states).all((1,2))):
                raise ValueError('partial fit')
            db.execute('INSERT INTO fits VALUES (?,?,?,?,?,?)',
                       (*key,pack(angle,'<f8'),pack(states,'<f8'),pack(status,'u1')))
            for (mode,rule),d in decisions.items():
                values=(None,)*5 if d is None else (*settings[mode],pack(d.n,'u1'),
                                      pack(d.score,'<f8'),pack(d.warning,'u1'))
                db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                           (*key,mode,rule,n,*values))


def run(a,db,stop):
    db.executescript(DDL)
    with read(a.cues) as src,read(a.moving) as moving,read(a.fixed) as fixed,read(a.models) as models:
        def meta(d):
            return {k:json.loads(v) for k,v in d.execute('SELECT * FROM meta')}
        parent=meta(src)
        own=meta(db)['hashes']
        if (parent['study']!='cue_direction_v1' or parent['hashes']['pairs']!=own['fixed']
                or parent['hashes']['moving']!=own['moving']
                or meta(moving)['hashes']['training']!=own['models']
                or meta(models)['hashes']['pairs']!=own['fixed']
                or any(meta(moving)['hashes'][k]!=own[k] for k in ('optics','rotating_anchor','anchor_offsets'))):
            raise ValueError('incompatible tracking inputs')
        settings=dict(ticks=TICKS.tolist(),onset=ONSET,delays=DELAYS,points=POINTS,levels=LEVELS,
                      warnings=RULES,status=CODES,scores=FIELDS,nominal_px=.5)
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(parent)),
                                                       ('settings',json.dumps(settings))])
        for j,take in enumerate(src.execute('SELECT * FROM takes ORDER BY id'),1):
            if j%5==1:
                stop()
            process(db,take,moving,fixed,models)
            if j%25==0:
                db.commit()
                print('Replayed',j,'of 125 recordings',flush=True)
    # Evaluate only after freezing every optical estimate, warning and missing code.
    with read(a.vectors) as targets:
        if meta(targets)['hashes']['source']!=own['cues']:
            raise ValueError('different scoring inputs')
        for i,config in db.execute('SELECT id,config FROM takes ORDER BY id'):
            truth=targets.execute('''SELECT t_s,e,north,up,ve,vn,vu FROM targets WHERE config=?
                                   AND tick>=45 ORDER BY tick''',(config,)).fetchall()
            if [round(r[0]*30) for r in truth]!=list(TICKS):
                raise ValueError('wrong query times')
            y=np.asarray(truth)[:,1:].reshape(-1,2,3)
            for name,delay,buf in db.execute('SELECT landmark,delay,states FROM fits WHERE id=?',(i,)):
                x=unpack(buf,(len(TICKS),2,3),'<f8')
                values=errors(x,y,np.array(parent['rules']['axis']))
                db.execute('INSERT INTO scores VALUES (?,?,?,?)',(i,name,delay,pack(values)))
    for table,n in (('takes',125),('sensors',375),('decisions',9000),('fits',1500),('scores',1500)):
        if db.execute('SELECT count(*) FROM '+table).fetchone()!=(n,):
            raise ValueError('incomplete '+table)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('cues','fixed','models','moving','vectors','output'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    files={k:getattr(a,k) for k in ('cues','fixed','models','moving','vectors')}
    for k in ('pixel_warning','pixel_warning_study','grid_fit','sync_warning','turn_sync',
              'turn_study','rotating_anchor','anchor_offsets','stereo_stream','pair_motion',
              'vector_errors','frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    files['optics']=Path(__file__).resolve().parents[1]/'optics.py'
    create(a,'pixel_warning_study_v1',files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
