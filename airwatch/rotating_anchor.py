"""Replay frozen reference-point calibration on a rotating, zooming camera."""
import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import numpy as np

from . import bounded_anchor as bounded
from .anchor_offsets import Model
from .anchor_study import smooth,solve
from .analysis_export import optional
from .frozen_pairs import create
from .live_delivery import select_motion
from .moving_audit import px,Q,replay
from .projective_delivery import check_control,evidence,states
from .reserve_protocol import digest

EXTRA="""
CREATE TABLE inputs(id INTEGER PRIMARY KEY REFERENCES takes,trace TEXT,selected TEXT,
 lens TEXT,fold_a TEXT,fold_b TEXT);
CREATE TABLE measurements(id INTEGER REFERENCES takes,slot INTEGER,eye INTEGER,ax REAL,ay REAL,
 cx REAL,cy REAL,width REAL,height REAL,visible INTEGER,nearby INTEGER,
 PRIMARY KEY(id,slot,eye)) WITHOUT ROWID;
CREATE TABLE decisions(id INTEGER,method TEXT,draw INTEGER,support_code TEXT,
 PRIMARY KEY(id,method,draw),FOREIGN KEY(id,method,draw) REFERENCES draws) WITHOUT ROWID;
"""


def restore(fold):
    return Model(**{k:np.asarray(v,float) for k,v in json.loads(fold).items()})


def batch(group,key,eye,fleet,start,actor,point):
    lens=group.lenses[eye]
    observations=[] if key is None else [(r[0],r[eye+1]) for r in group.tracks[key].matches]
    slots=np.array([s for s,_ in observations],int)
    pixels=np.asarray([(*r['anchor_px'],*r['center_px'],r['width_px'],r['height_px'])
                       for _,r in observations],float).reshape(-1,6)
    # The scorer checks the frozen matches. Its masks are never passed into the fit.
    if len(slots):
        _,inside=lens.project(point(start+slots/30.))
        near=px.proximity((lens,[(s/30.,r) for s,r in observations],{}),fleet,start,actor)
    else:
        inside=near=np.zeros(0,bool)
    # The anchor and offset paths require no projected reference coordinates.
    return (lens,slots,pixels,np.zeros((len(slots),2)),inside&near),inside,near


def process(a,db,src,study,idx,row):
    sha,cohort,take,config,sky,actor,t0,seed,trace,job=row
    ref=study.execute("""SELECT seed,source,config,sky,aircraft,start_s,profile
            FROM takes WHERE cohort=? AND take_id=?""",(cohort,take)).fetchone()
    if ref!=(seed,sha,config,sky,actor,t0,'guarded'):
        raise ValueError('wrong split or recording')
    path=a.traces/f'job{job:03}'/'motion.json'
    if digest(path)!=trace:
        raise ValueError('different images or detector')
    data=json.loads(path.read_bytes())
    samples=[dict(slot=r['slot'],views=r['views']) for r in data['samples']]
    group,tracks=replay(dict(cameras=data['cameras'],summary=data['summary'],samples=samples))
    key,first=select_motion(tracks)
    prior=src.execute("""SELECT first_slot,track_a,track_b FROM selections
               WHERE sha=? AND mode='similarity'""",(sha,)).fetchone()
    if prior!=(first,*(key if key else (None,None))):
        raise ValueError('changed optical designation')
    db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?,?,?)',
               (idx,cohort,take,config,sky,'guarded',actor,t0,seed,sha,first))
    folds=[r[0] for r in study.execute("""SELECT calibration FROM folds WHERE profile='guarded'
            AND seed=? AND n_seeds=4 ORDER BY eye""",(seed,))]
    if len(folds)!=2:
        raise ValueError('missing training folds')
    db.execute('INSERT INTO inputs VALUES (?,?,?,?,?,?)',
          (idx,trace,json.dumps(key),json.dumps(data['cameras']),*folds))
    available={r['slot'] for r in samples}
    fleet,start,target,point,truth=px.reference(config)
    if start!=t0 or target!=actor:
        raise ValueError('wrong scorer')
    axis=px.pair.basis()[0]
    def pos(t):
        return point(start+t)
    sides=[]
    for eye in (0,1):
        side,inside,near=batch(group,key,eye,fleet,start,actor,point)
        sides.append(side)
        db.executemany('INSERT INTO measurements VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                ((idx,int(s),eye,*map(float,p),int(v),int(n)) for s,p,v,n in
                 zip(side[1],side[2],inside,near,strict=True)))
    slots=sides[0][1]
    good=sides[0][-1]&sides[1][-1]
    points=[]
    if len(slots):
        models=list(map(restore,folds))
        for rule in ('anchor','offset'):
            xyz,valid,_,_=solve(sides,rule,models)
            if not valid.all():
                raise ValueError('inconsistent rays, need explicit missingness comparison')
            points.append(xyz)
    else:
        points=[np.empty((0,3)),np.empty((0,3))]
    delta=points[1]-points[0]
    db.executemany('INSERT INTO motion VALUES (?,?,?,?,?,?,?,?,?)',
            ((idx,int(s),*map(float,p),*map(float,d),float(np.linalg.norm(d)))
             for s,p,d in zip(slots,points[0],delta,strict=True)))
    original=states(src,sha,'similarity')
    for method in bounded.RULES:
        coords=bounded.apply(*points,method)
        x,reasons=smooth(slots,coords,np.ones(len(slots),bool),available,first)
        flags=np.zeros(len(Q),bool)
        rows=[]
        for tick,((reason,count),t) in enumerate(zip(reasons,Q,strict=True)):
            s=round(t*30.)
            if reason=='supported' and not good[(slots<=s)&(slots>=s-60)].all():
                flags[tick]=True
                reason='unsupported'
            p,v=x[tick]
            err=p-truth[0][tick]
            values=(*p,*v,err@axis,err[2],(v-truth[1][tick])@axis)
            rows.append((idx,method,tick,float(t),reason,count,*map(optional,values)))
        db.executemany('INSERT INTO epochs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',rows)
        calls=list(evidence((x,flags,None),actor,pos,axis))
        if method=='anchor':
            np.testing.assert_allclose(x,original[0],rtol=0.,atol=1.e-6,equal_nan=True)
            np.testing.assert_array_equal(flags,original[1])
            check_control(src,sha,'similarity',calls)
        db.executemany('INSERT INTO draws VALUES (?,?,?,?,?,?,?,?,?,?)',
                   ((idx,method,*r[:-1]) for r in calls))
        db.executemany('INSERT INTO decisions VALUES (?,?,?,?)',
                   ((idx,method,r[0],r[-1]) for r in calls))


def run(a,db,stop):
    db.executescript(bounded.DDL+EXTRA)
    def read(path):
        return closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True))
    with read(a.source) as src,read(a.training) as study:
        def metadata(handle):
            return {k:json.loads(v) for k,v in handle.execute('SELECT * FROM meta')}
        calibration=metadata(study)
        parent=metadata(src)
        hashes=metadata(db)['hashes']
        if (parent['study']!='projective_audit_v1' or calibration['study']!='anchor_study_v1'
                or any(calibration['hashes'][k]!=hashes[k] for k in
                       ('flight','optics','anchor_offsets','queue_deadlines','stereo_stream'))):
            raise ValueError('different calibration, geometry or replay')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(parent)),
             ('training',json.dumps(calibration)),('limits_m',json.dumps(bounded.LIMITS))])
        rows=list(src.execute("""SELECT s.*,r.trace,r.job FROM sources s JOIN runs r USING(sha)
                            WHERE mode='similarity' ORDER BY config,sky"""))
        if len(rows)!=15:
            raise ValueError('incomplete projective inputs')
        for i,row in enumerate(rows,1):
            stop()
            process(a,db,src,study,i,row)
            db.commit()
            print('Applied frozen folds',i,'of 15',flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','training','traces','output'):
        p.add_argument(k,type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    modules=('rotating_anchor','projective_delivery','bounded_anchor','anchor_study','anchor_offsets',
             'queue_deadlines','stereo_stream','moving_audit','live_delivery','live_group_audit',
             'absolute_gap','persistent_trials','frozen_pairs')
    files={k:Path(__file__).with_name(k+'.py') for k in modules}
    for k in ('flight','optics'):
        files[k]=Path(__file__).resolve().parents[1]/(k+'.py')
    create(a,'rotating_anchor_v1',dict(files,source=a.source,training=a.training),
           lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
